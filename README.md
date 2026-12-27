# Asterline

A cloud-hosted workspace for checking proposed fixes to small decision functions.
The existing GitHub repository, Vercel domain, environment keys and workspace filename remain stable.

## Development

Open this private repository in VS Code or use the included dev container within your GitHub quota.
No cloud workspace starts automatically. Check billing limits before creating one.
Install dependencies with `python -m pip install --no-cache-dir -r requirements.txt`.
Run `python -m unittest -v` and `python benchmark.py`. Start locally with `python local_server.py --open`.
The cloud editor can run tests without real credentials. Use the deployed site for interactive login.
The local server requires a separate registered loopback callback on the selected port and environment variables.

## Sign-in

In Vercel Production set REPAIRFLOW_SESSION_SECRET to a unique high-entropy random value of at least 32 characters.
For each provider set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET or MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET.
Microsoft defaults to personal accounts (consumers). Use Web callbacks exactly as shown.

- https://repairflow-workbench.vercel.app/auth/callback/google
- https://repairflow-workbench.vercel.app/auth/callback/microsoft

Redeploy after configuration. Check /auth/session for available providers. Test sign-in, a sample run,
sign-out and denial from another browser. Never commit credentials or OAuth downloads.
Signed cookies hold the provider identity and temporary authorization state. No persistent project database,
central session revocation or role-based permissions are implemented. Every authenticated account has the same capabilities.

## What the checks mean

Paste a single Python function or one Java method or JavaScript named function.
The latter support scalar parameters, braced comparisons and scalar returns with semicolons.
Use small integers and consistent types. The normalized interpreter does not implement native language
type checking, overflow or coercion. Line numbers for Java and JavaScript refer to normalized code.
No uploaded program is launched. Public GitHub and ZIP scanning is Python-only. The archive fingerprint
identifies the submitted bytes but does not preserve a copy. Caller suggestions use simple names and may be ambiguous.
Search uses TF-IDF. Browser Qwen is optional and downloads model assets on demand. The server receives source and tests.
Run history is in tab memory. Reports contain source and should be handled privately.

## Reproducible baseline

The ten synthetic Python cases produce eight visible-test candidates. Independent checks reject two,
leaving six passing and two unresolved. Of 31 interpreted operator mutants across passing fixes,
visible tests detect 30 and independent tests detect zero additional mutants. Equivalent mutants are possible.
This is a rule-search teaching benchmark, not evidence of model quality on production repositories.

## Remaining work

Microsoft provider validation, shared project roles, isolated multi-file execution, graph resolution,
agent orchestration, learned ranking and approved GitHub writes remain outside this release.

## Review workflow

Google sign-in, the ticket example and logout were verified on production. Google remains in testing mode.
Project files contain one function, its specification and tests. They are encrypted on the server
with an account-specific key derived from the session secret and returned to the user.
Changing the provider, subject identifier or signing secret prevents reopening. Keep original sources.
No cross-device synchronization or account recovery is provided.

The review compares up to 32 rule changes, retains up to three alternatives that satisfy visible
tests and probes up to 48 inputs per alternative. Witness inputs are questions for a reviewer.
Only the selected patch receives the independent verdict. To reproduce the 12-run comparison
open Compare verification methods and choose Run 12 examples. Four behaviors are repeated
in three syntaxes. Twelve pass visible tests and nine pass independent checks. These results
do not measure general model accuracy or native runtime compatibility.

## Studio

Repository accepts owner/repo or a public GitHub HTTPS repository URL. Blank branch means the
default branch. Private sources require an authorized ZIP upload to the server. Select a supported
function and inspect the clickable reverse call tree. Name-only matching can conflate functions,
and recursion is deduplicated. Traversal stops at 32 callers or four levels. Retest suggestions are static.

Agents shows the active workflow. Browser AI uses one shared Qwen model with diagnosis, patch
and review prompts. These roles cannot execute native code or push changes. The baseline uses rules.
The operator ranker is a small logistic model, retrained deterministically from synthetic examples.
Run python ranking.py. It ties first-match selection at 72/168 on repeated patterns with new
thresholds. Scores are experimental, not confidence estimates. Download review notes after verification.
