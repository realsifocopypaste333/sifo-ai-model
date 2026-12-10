# Learning and training

## The learning ladder

### 1. Memory update

Persist a conversation event, preference, fact or task result. This changes the memory store, not model weights.

### 2. Knowledge acquisition

Ingest documents or structured information, extract metadata, index content and retain provenance and licensing details.

### 3. Skill acquisition

Add a capability as a versioned skill with a manifest, explicit permissions, implementation and tests. A skill must pass validation before activation.

### 4. Incremental statistical learning

Update suitable lightweight classifiers, ranking models or predictors using bounded, validated data. Track drift and evaluate before promotion.

### 5. Neural adaptation

Fine-tune adapters or model parameters using an appropriate training runtime and dataset. Run as a separate optional worker when the serving host lacks resources.

### 6. Foundation-model training

Pretraining a general language model requires substantial datasets, compute, storage, engineering and evaluation. It is not a 2 GB deployment feature and is not part of the initial MVP.

## Training lifecycle

1. Define an objective and measurable baseline.
2. Verify dataset rights, provenance and quality.
3. Version the dataset and configuration.
4. Split training/validation/test data to avoid leakage.
5. Run training in an isolated worker with resource and time limits.
6. Evaluate task quality, safety, regressions and resource requirements.
7. Promote only after passing acceptance gates.
8. Preserve the prior artifact and support rollback.

## Avoiding false learning claims

A conversation stored in SQLite is memory, not weight training. A newly installed skill extends system capability, but does not necessarily alter the neural model. A changed model artifact must be traceable to a documented training or adaptation run.
