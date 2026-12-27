# Asterline review workflow

Run python upstream_eval.py to reproduce the pinned QuixBugs comparison. It fetches an archive in memory and interprets two specific operations with a 128-step cap. Matching the upstream fix is a consistency check. The transformations already encode the known fixes. This is unsuitable for estimating generalization.

## Optional Linux maintainer runner

The website does not have a container daemon or repository write credentials. Export plain JSON only on a trusted device. It contains the source, visible tests and independent cases. Delete it after review. Use a disposable Linux worker with rootless Docker, gVisor runsc configured, and a reviewed local Python image. Never expose the Docker socket to the website. No image is pulled automatically. This path supports the validated Python subset only.

    python release_gate.py review.json --image sha256:IMAGE_ID

Use an authenticated GitHub CLI with minimal target repository permissions for a read-only diff preview.

    python release_gate.py review.json --image sha256:IMAGE_ID --pr owner/repo src/file.py main

Review the file and CI workflows before publishing. Branch creation can trigger workflows and consume CI quota. Repeat with --approve and type the displayed review phrase only if authorized. The command checks the base again, creates a unique branch and opens a draft. It never merges. A failed API call may leave a branch for manual cleanup. GitHub draft support depends on the repository. Do not enable paid services.

The UI regression log measures preservation of previously passing visible cases. Independent cases run after candidate selection. Neither replaces repository CI. The static Python caller graph resolves common aliases and unique bare names heuristically. Review dynamic dispatch and ambiguous imports manually.
