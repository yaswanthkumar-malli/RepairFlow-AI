# RepairFlow AI

A local workbench for finding and fixing functional mistakes in small Python functions. Compare an offline operator search with an optional local language model. Review the original, candidate and withheld checks before downloading a change.

## Vercel website

Import the private GitHub repo with the FastAPI preset and the repository root. Set production to main, using the default build settings. The site exposes /health with the deployed revision and AI availability. Each connected main push should trigger a deployment. The app stores history only in the browser tab. Use sample inputs only on hosted sites.

Hosted rule search works without a key. For optional hosted AI, restrict site access first and set REPAIRFLOW_AI_URL (full HTTPS chat completions endpoint supporting JSON), REPAIRFLOW_MODEL and REPAIRFLOW_KEY in Vercel server environment variables, then redeploy. Requests can incur costs depending on the provider. Never put keys in Git. Without those variables the hosted UI hides model actions. Local Ollama is independent.

## Run

Extract the ZIP first. Use Python 3.11+ with no third-party packages required. On Windows double-click Start.cmd. Else run `python local_server.py --open` from the project directory. Visit http://127.0.0.1:8765 and stop the server with Ctrl+C.

1. Keep the Ticket price example and click **Run tests**, then **Repair & verify**. The original fails at age 18. Check the comparison operator and the two independent checks before approving the download.
2. Select **False fix** and run again. A plausible repair fails at 6. The download is blocked. This illustrates why independent checks matter.
3. Import a single .py function, a local ZIP or a public GitHub repo (owner/repo and branch). For a private project use a local ZIP. Archives are read in memory up to 5 MB, scanning the first 500 entries, up to 80 KB per Python file and 1 MB of source, listing up to 60 supported functions.
4. Enter a requirement and test rows as JSON. Each row contains the arguments followed by the expected result, e.g. [[2,3,6],[4,5,20]] for multiplication. Use unique inputs across both sets. Keep additional cases separate from model prompts. Download the report or export pytest cases alongside corrected.py. Pytest is optional and only needed to run exported tests externally.

## Generative AI

On the website, choose **Browser AI · Qwen** for optional WebGPU inference. The first request downloads several hundred MB from a third-party model host. Draft tests from the requirement, review the outputs, and choose Run tests**, then **Repair & verify. The model runs on your device. The application sends code, tests and the proposed change to the backend for verification. Use teaching examples only. Devices without WebGPU can use rule search. The separate hosted provider is optional.

For the ticket example, **Draft threshold tests** uses a fixed English number pattern. It is deterministic and replaces both sets of examples. Adjust the independent cases before a real evaluation. Browser AI receives no hidden examples. For functions with one operator, Qwen chooses a replacement and can retry once after a visible failure. Other functions use one proposal. A failed independent test blocks export of the patch.

With Ollama installed locally, run `ollama pull qwen2.5-coder:1.5b` and ensure Ollama is running. This downloads model weights separately. Set the model field to another installed coding model if preferred. **Draft with AI** uses the function signature and requirement and replaces the visible cases. Check every expected result. Select **Local AI · Ollama** for model-generated fixes. Local inference sends source, visible cases and failure feedback to localhost:11434 with at most three attempts. Model availability, accuracy and speed depend on the computer. The default offline search is deterministic and does not interpret natural language.

## Design and scope

Browser → local Python server → AST parser → bounded interpreter → Ochiai line ranking → candidate search or model feedback → verification → review. SQLite retains the last ten runs including inputs locally. Use Run history to clear them. No credentials are required. Do not expose the server to a network.

The interpreter supports plain functions taking 1–6 integer or boolean arguments, assignments, branches, comparisons and basic arithmetic. Calls, annotations, loops, imports, objects, floats and external side effects are unsupported. Uploaded Python is never run by exec or eval. Use trusted teaching examples only. This is a limited interpreter, not an isolation system for arbitrary code. Candidate source is regenerated from the AST and may lose comments. Read outputs before using them. Exports are single functions, not edits to the repository.

The offline search tries up to 60 single operator replacements on ranked lines. A high Ochiai score means the line ran disproportionately often on failing cases. The first candidate satisfying visible cases is checked on separate inputs once. Failing independent checks block approval. Passing finite checks cannot prove correctness. GitHub import is read-only. Repository-wide execution, automated PRs, RAG and mutation scoring are outside this prototype.

## Prototype v1 demonstration

Open https://repairflow-workbench.vercel.app/ and click **Try an example**. Run the ticket tests. Line 4 ranks first with an Ochiai score of 0.577 because the failing case reaches the low-price return. The comparison on line 2 is the cause. Use **Repair & verify** to compare the original and proposed code. For False fix, show how the hidden input 6 catches an incorrect change from > to >=.

Run python benchmark.py for all 10 hand-authored cases. Six baseline patches pass both sets, two fail held-out cases and two remain unresolved. This is a small teaching dataset, not a QuixBugs or Qwen performance claim. Benchmark the optional model separately with the same cases. The hosted page uses browser Qwen 0.5B, while the local server can check Ollama via /ollama. The hosted UI does not call Ollama.

## Development

Run `python -m unittest -v`. CI runs the same checks. The model tests use simulated responses so CI needs no model or paid API. A useful experiment is to compare the two modes using identical visible tests and previously unseen cases. Record valid cases, candidate count, visible pass rate and independent pass rate separately.

Research references: [Conversational Automated Program Repair](https://arxiv.org/abs/2301.13246), [LLM unit test generation](https://arxiv.org/abs/2302.06527) and [QuixBugs](https://github.com/jkoppel/QuixBugs). The included examples are small teaching cases, not benchmark results.
