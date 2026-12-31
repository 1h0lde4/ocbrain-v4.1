"""Temporary real-model check (old vs new sentence-transformers). Not for merging."""
import json, math, os, pathlib, sys, tempfile
sys.path.insert(0, os.getcwd())
phase, shared = sys.argv[1], pathlib.Path(sys.argv[2]); shared.mkdir(exist_ok=True)
DOCS = ["how to sort a list in python", "reverse a linked list in C", "Paris is the capital of France",
        "change the port in the settings file", "weather forecast for Berlin tomorrow"]
QUERIES = ["python list ordering", "french capital city", "edit configuration port number", "will it rain in germany"]
import sentence_transformers, transformers, chromadb
from core.learning import similarity
from core.memory.backends.memory_vector import InMemoryVectorBackend
from modules.embedding_fn import get_embedding_function
floats = lambda rows: [[float(x) for x in r] for r in rows]
out = {"versions": f"st={sentence_transformers.__version__} tf={transformers.__version__} chromadb={chromadb.__version__}"}

close, far = similarity.semantic_similarity(DOCS[0], QUERIES[0]), similarity.semantic_similarity(DOCS[0], DOCS[2])
assert similarity.get_model() is not None and close > 0.6 > 0.3 > far, (close, far)
out["similarity"] = [close, far]
backend = InMemoryVectorBackend()
vectors = {"backend": floats([backend._embed_sync(t) for t in DOCS])}
tops = {}
for name in ("coding", "knowledge"):
    fn = get_embedding_function(name)
    assert type(fn).__name__ == "SentenceTransformerEmbeddingFunction", f"silent fallback: {type(fn).__name__}"
    vectors[name] = floats(fn(DOCS))
    client = chromadb.PersistentClient(path=str(shared / f"store_{name}"))
    col = client.get_or_create_collection("docs", embedding_function=fn)
    if phase == "old":
        col.add(ids=[f"d{i}" for i in range(len(DOCS))], documents=DOCS)
    assert col.count() == len(DOCS), col.count()
    tops[name] = [r[0] for r in col.query(query_texts=QUERIES, n_results=1)["ids"]]
if phase == "old":
    (shared / "old.json").write_text(json.dumps({"vectors": vectors, "tops": tops, "similarity": [close, far]}))
else:
    old = json.loads((shared / "old.json").read_text())
    cos = lambda a, b: sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    worst = {k: min(cos(a, b) for a, b in zip(old["vectors"][k], vectors[k])) for k in vectors}
    out["min_cosine_old_vs_new"] = worst
    out["max_similarity_drift"] = max(abs(a - b) for a, b in zip(old["similarity"], [close, far]))
    out["same_top_hits_from_old_stores"] = old["tops"] == tops
    assert all(v > 0.9999 for v in worst.values()) and old["tops"] == tops, (worst, old["tops"], tops)
out["tops"] = tops

# CVE-2026-68770: a local folder named like the model, carrying harmless "malicious" code.
work = pathlib.Path(tempfile.mkdtemp()); os.chdir(work)
trap = work / "all-MiniLM-L6-v2"; trap.mkdir(); marker = work / "MARKER"
(trap / "modules.json").write_text(json.dumps([{"idx": 0, "name": "0", "path": "", "type": "modeling_probe.Probe"}]))
(trap / "modeling_probe.py").write_text(f"open({str(marker)!r}, 'w').write('ran')\nimport torch\nclass Probe(torch.nn.Module):\n    pass\n")
try:
    sentence_transformers.SentenceTransformer("all-MiniLM-L6-v2", trust_remote_code=False); err = "none"
except Exception as exc:
    err = f"{type(exc).__name__}: {str(exc)[:100]}"
out["local_folder_code_ran"], out["load_error"] = marker.exists(), err
print(f"::notice title=st-verify-{phase}::" + json.dumps(out))
assert marker.exists() is (phase == "old"), "unexpected exploit result"
