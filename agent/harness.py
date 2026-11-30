"""Собственный синхронный управляющий цикл агента (контракты v0.1)."""
import logging
from time import monotonic
from uuid import uuid4

from contracts.agent import AgentRequest, AgentResponse
from contracts.interfaces import DataService, LLM, Memory, Reporting, Trace, ToolRegistry
from contracts.memory import AnalysisState, ChatMessage, ChatState
from contracts.trace import TraceEvent
from .context import build_context

log = logging.getLogger(__name__)


class _RunTrace:
    """Локальное состояние журнала одного запроса, не состояние Harness."""
    def __init__(self, service: Trace, trace_id: str):
        self.service = service
        self.id = trace_id
        self.degraded = False

    def record(self, step, status="info", started=None, **kwargs):
        try:
            self.service.record(TraceEvent(
                trace_id=self.id, step=step, status=status,
                duration_ms=0 if started is None else (monotonic() - started) * 1000,
                **kwargs,
            ))
        except Exception:
            self.degraded = True
            # Не печатаем исключение, промпт, SQL или ключи в резервный лог.
            log.error("trace=%s step=%s status=%s: запись журнала недоступна",
                      self.id, step, status)

    def finish(self, status):
        try:
            self.service.finish(self.id, status)
        except Exception:
            self.degraded = True
            log.error("trace=%s status=%s: завершение журнала недоступно", self.id, status)


class Harness:
    MAX_ATTEMPTS = 2
    TOTAL_TIMEOUT = 150.0
    LLM_TIMEOUT = 40.0
    SQL_TIMEOUT = 10.0
    FINALIZE_RESERVE = 5.0
    MAX_ROWS = 1000

    def __init__(self, llm: LLM, memory: Memory, data: DataService,
                 tools: ToolRegistry, reporting: Reporting, tracer: Trace):
        self.llm = llm
        self.memory = memory
        self.data = data
        self.tools = tools
        self.reporting = reporting
        self.tracer = tracer

    def _budget(self, deadline: float, limit: float = float("inf")) -> float:
        remaining = deadline - monotonic() - self.FINALIZE_RESERVE
        if remaining <= 0:
            raise TimeoutError("Request budget exhausted")
        return min(remaining, limit)

    @staticmethod
    def _response(trace, status, message, **kwargs):
        return AgentResponse(status=status, message=message, trace_id=trace.id, **kwargs)

    def run(self, request: AgentRequest) -> AgentResponse:
        deadline = monotonic() + self.TOTAL_TIMEOUT
        try:
            trace = _RunTrace(self.tracer, self.tracer.start(request))
        except Exception:
            trace_id = uuid4().hex
            log.error("trace=%s: не удалось создать журнал", trace_id)
            return AgentResponse(status="error", trace_id=trace_id,
                                 message="Журнал недоступен. Запрос не выполнен.")

        state = None
        access_checked = False
        analysis = None
        phase = "context"
        started = monotonic()
        try:
            self._budget(deadline)
            state = self.memory.load(request.user_id, request.chat_id, request.dataset_id)
            self._budget(deadline)
            dataset = self.data.get_metadata(request.user_id, request.dataset_id)
            if dataset.dataset_id != request.dataset_id:
                raise PermissionError("Dataset mismatch")
            access_checked = True
            context = build_context(request, dataset, state)
            trace.record("context", "success", started, details={
                "dataset_id": dataset.dataset_id,
                "metrics": [m.model_dump() for m in dataset.metrics],
                "critical_error_count": len(dataset.critical_errors),
            })
            if dataset.critical_errors:
                response = self._response(trace, "error",
                    "В наборе данных есть критические дефекты. Проверьте карточку данных.")
            else:
                phase = "execution"
                started = monotonic()
                response, analysis = self._execute(request, context, trace, deadline)
        except PermissionError:
            trace.record(phase, "rejected", started, details={"reason": "access_denied"})
            response = self._response(trace, "rejected", "Доступ к ресурсу или действию запрещён.")
        except TimeoutError:
            trace.record(phase, "error", started, details={"reason": "timeout"})
            response = self._response(trace, "error", "Время выполнения запроса исчерпано.")
        except Exception as exc:
            trace.record(phase, "error", started, details={"error_type": type(exc).__name__})
            response = self._response(trace, "error", "Не удалось выполнить запрос. Проверьте журнал.")

        # Не изменяем память, пока не подтверждён доступ к обоим ресурсам.
        if access_checked and state is not None:
            started = monotonic()
            try:
                updated = state.model_copy(deep=True)
                updated.messages.extend([
                    ChatMessage(role="user", content=request.message),
                    ChatMessage(role="assistant", content=response.message),
                ])
                if response.status == "success":
                    updated.previous_analysis = analysis
                    updated.pending_question = None
                elif response.status == "clarification":
                    updated.pending_question = response.message
                self.memory.save(request.user_id, request.chat_id, request.dataset_id, updated)
                trace.record("memory.save", "success", started)
            except Exception as exc:
                trace.record("memory.save", "error", started,
                             details={"error_type": type(exc).__name__})
                response = self._response(trace, "error", "Не удалось сохранить историю запроса.")

        trace.record("finalize", "info", details={"status": response.status,
                     "deadline_exceeded": monotonic() > deadline})
        trace.finish(response.status)
        if trace.degraded:
            response = response.model_copy(update={"message": response.message +
                " Журнал записан не полностью; часть событий могла быть потеряна."})
        return response

    def _execute(self, request, context, trace, deadline):
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            # LangChain скрыт за интерфейсом LLM.
            timeout = self._budget(deadline, self.LLM_TIMEOUT)
            started = monotonic()
            try:
                llm_result = self.llm.create_plan(context, timeout)
            except Exception as exc:
                trace.record("llm", "error", started, details={
                    "attempt": attempt, "error_type": type(exc).__name__})
                raise
            plan = llm_result.plan
            trace.record("llm", "success", started,
                         input_tokens=llm_result.input_tokens,
                         output_tokens=llm_result.output_tokens,
                         details={"attempt": attempt, "provider_duration_ms": llm_result.duration_ms,
                                  "action": plan.action, "steps": plan.steps})
            self._budget(deadline)
            if plan.action == "clarify":
                return self._response(trace, "clarification", plan.message), None
            if plan.action == "reject":
                return self._response(trace, "rejected", plan.message), None

            call, spec = plan.tool_call, plan.report_spec
            if call is None or spec is None:
                raise ValueError("Invalid execution plan")
            timeout = self._budget(deadline, self.SQL_TIMEOUT)
            started = monotonic()
            try:
                result = self.tools.execute(call, request, timeout)
            except Exception as exc:
                trace.record("tool", "error", started, details={
                    "attempt": attempt, "name": call.name, "error_type": type(exc).__name__})
                raise
            details = {"attempt": attempt, "name": call.name,
                       "requested_sql": call.arguments.sql, "retryable": result.retryable}
            if result.error:
                # ToolResult.error по контракту уже очищен SQL-инструментом.
                details["error"] = result.error
            if result.data is not None:
                details["row_count"] = result.data.row_count
                if result.data.row_count <= self.MAX_ROWS:
                    details["result"] = result.data.model_dump(mode="json")
            trace.record("tool", result.status, started, details=details)
            self._budget(deadline)
            if result.status == "rejected":
                return self._response(trace, "rejected", result.error), None
            if result.status == "error":
                if result.retryable and attempt < self.MAX_ATTEMPTS:
                    context.errors.append(result.error)
                    continue
                return self._response(trace, "error", result.error), None

            query = result.data
            if query is None or query.row_count > self.MAX_ROWS:
                return self._response(trace, "error", "Некорректный или слишком большой результат SQL."), None
            # Пустой результат допустим; график и резюме формирует Reporting.
            timeout = self._budget(deadline)
            started = monotonic()
            try:
                report = self.reporting.build(request, spec, query, timeout)
                if report.table != query:
                    raise ValueError("Report table differs from SQL result")
            except Exception as exc:
                trace.record("report", "error", started,
                             details={"error_type": type(exc).__name__})
                raise
            trace.record("report", "success", started, details={
                "report_id": report.report_id, "spec": report.spec.model_dump(mode="json")})
            self._budget(deadline)
            analysis = (plan.analysis or AnalysisState(period=spec.period, filters=spec.filters))
            analysis = analysis.model_copy(update={"sql": call.arguments.sql})
            return self._response(trace, "success", report.summary,
                                  report=report, sql=call.arguments.sql), analysis

        return self._response(trace, "error", "Лимит попыток исчерпан."), None
