"""DEF-04 / FZ-06 probe: when an in-flow request is made through AdapterRuntime.invoke() with a trace id already active in the
current context, does the CapabilityRequest the adapter receives carry that identity?
A stub adapter records request.trace_id; the active trace id is set with core.observability.tracer.set_trace_id().
Run from the repo root with HOME at an empty directory. In-process; the event stream is not attached."""
import asyncio, sys, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from core.capabilities.adapter_runtime import AdapterRuntime
from core.capabilities.capability import BaseAdapter, CapabilityContract, CapabilityResult
from core.capabilities.registry import CapabilityRegistry
from core.capabilities.resource import ResourceManager
from core.observability.tracer import set_trace_id, get_trace_id

SEEN = []
class RecordingAdapter(BaseAdapter):
    adapter_name = "recording"
    capability_type = "probe.identity"
    async def execute(self, request, resources):
        SEEN.append(request.trace_id)
        return CapabilityResult(success=True, output="ok")

async def main():
    reg = CapabilityRegistry()
    reg.register_capability(CapabilityContract(capability_type="probe.identity", description="identity probe"))
    reg.register_adapter("probe.identity", RecordingAdapter())
    rt = AdapterRuntime(reg, ResourceManager())
    set_trace_id("ACTIVE-TRACE-ID-FOR-THIS-QUERY")
    active = get_trace_id()
    await rt.invoke("probe.identity", payload={"x": 1})
    await rt.invoke("probe.identity", payload={"x": 2})
    print("active trace id in the calling context:", active)
    print("trace ids the adapter received:", SEEN)
    print("any equal to the active id:", any(t == active for t in SEEN), "| distinct ids received:", len(set(SEEN)))

asyncio.run(main())
