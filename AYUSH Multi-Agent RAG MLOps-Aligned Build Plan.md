# AYUSH Multi-Agent RAG: MLOps-Aligned Build Plan

Oct 15, 2026 · @Arnab Goswami

Revised November 14, 2026 · Review findings incorporated

## Summary

Build an AYUSH knowledge engine and a reproducible research comparison first. The initial scope is **one classical text, approximately 100 herbs, three specialized retrieval agents, local inference on team devices, and a 12-week horizon**. The selected corpus determines the tradition covered; a one-text prototype does not establish coverage of every AYUSH system.

The minimum application uses FastAPI, three retrieval workers, PostgreSQL with pgvector and relational facts, Valkey, Ollama, Docker Compose, and a responsive dashboard. DVC versions permitted data artifacts; MLflow records experiments. Both are supporting tools rather than dependencies of every query. Begin with pretrained models and manual service placement. Fleet scheduling, high availability, Airflow, dedicated model servers, and self-hosted Git/CI are optional extensions with explicit adoption triggers.

All inference, including evaluation judges, runs on team devices. There are no paid inference or hosting dependencies. Hardware, electricity, bandwidth, storage, and maintenance still have costs. Low latency is a measured outcome, not an assumed property of local models or concurrent agents.

This revision replaces infrastructure-first milestones and references to an unavailable earlier design with the requirements below. It does not claim that these components already exist: the repository currently contains a README and this plan.

## Delivery outcomes and acceptance evidence

| Outcome | First-release requirement | Evidence of completion |
| --- | --- | --- |
| Unified knowledge engine | Vector and lexical retrieval over passages, plus source-backed relational taxonomy and plant/chemical facts in one Postgres instance | Questions requiring classical and structured evidence, with inspectable retrieved records |
| Automated entity resolution | Map supported vernacular, Sanskrit, transliterated, and botanical mentions to canonical medicinal entities or explicit candidate sets | Held-out precision, recall, and unresolved/ambiguous rates by language or script |
| Distributed multi-agent orchestration | A bounded state machine coordinates classical, pharmacopeia, and chemistry/taxonomy workers; demonstrate execution across at least two physical devices | Concurrent traces with worker identity, deadlines, and a simulated worker failure |
| Complete citation coverage | Every emitted factual claim has validated evidence references with an edition and exact passage or structured-entry locator | Deterministic citation checks pass for every emitted factual claim; semantic support is evaluated separately |
| Web application | Responsive query interface, live execution traces, cited results, conflicts, ambiguity, and degraded-run status | A repeatable demo, accessibility checks, and latency/concurrency measurements on declared hardware |
| Benchmark and publication artifacts | Compare dense, hybrid, and multi-agent retrieval under controlled conditions | Frozen evaluation manifest, reproducible configurations, raw results where permitted, error analysis, and a benchmark report |

**Cross-modal readiness gate:** the working prototype combines multilingual text and structured records. Before retaining “cross-modal” in the publication title, define the modalities, their alignment task, and benchmark questions requiring evidence from both. OCR alone is preprocessing, not evidence of image retrieval. Plant-image search and chemical-structure similarity are outside this first-release scope unless separately approved with a revised dataset and schedule. If the intended contribution remains heterogeneous text and records, use that description in the title and claims.

## Minimum stack and optional learning tools

The tool list is a learning map, not a requirement to operate every service. Reuse the current Git repository and choose one dependency workflow; do not build provider abstractions or services for hypothetical future deployments.

| Component | Minimum implementation | Add more only when |
| --- | --- | --- |
| Python and FastAPI | Typed request/evidence contracts, asynchronous coordinator, worker HTTP endpoints, and SSE events | Measured requirements exceed the existing package and framework |
| PostgreSQL and pgvector | Passages, vectors, lexical indexes, entity assertions, structured facts, and run ledger | Required graph traversals cannot be expressed clearly and efficiently in SQL |
| Three retrieval workers | Classical, pharmacopeia, and chemistry/taxonomy roles; reuse one application image with role configuration | Isolation or profiling justifies another service |
| Valkey | Disposable response cache using keys that include corpus, model, configuration, and query identity | Measurements justify additional cache layers |
| Ollama and Hugging Face libraries | One pinned local generation checkpoint; pretrained embedding model loaded by retrieval code | Independent data and measured errors justify training, or profiling justifies dedicated serving |
| Compose and dashboard | Local development profile and manually configured multi-device endpoints; responsive React dashboard | Fleet operation becomes a measured requirement |
| DVC | Version permitted corpus artifacts, embeddings, split manifests, and checksums; use a local or member-shared remote | Artifact sharing and capacity justify Garage or another approved store |
| MLflow | On-demand local experiment tracking and model metadata with backed-up artifacts | A shared team tracking server becomes necessary |
| Git and CI | Existing repository; one repeatable lint, type-check, test, and smoke-evaluation workflow | A hosting restriction requires Forgejo/Woodpecker; operating them is otherwise deferred |
| Batch ingestion and evaluation | Explicit commands, optionally connected through DVC stages | Regular scheduling and retries justify Airflow/Astro; distribute jobs only when resource contention warrants it |
| Annotation | Versioned review files for the initial question collection | Reviewer coordination justifies Label Studio |
| Monitoring | Run-ledger summaries and dashboard diagnostics | Operational use justifies Grafana read-only SQL views or node monitoring |

Optional learning extensions include Garage replication, a private image registry, k3s, CloudNativePG, capability discovery, Airflow/Celery, Ray, TEI, a separate NLI server, vLLM/llama.cpp, Forgejo/Woodpecker, Label Studio, and Grafana. None is a first-release gate. DagsHub-, SageMaker-, or cloud-oriented learning topics can be documented through the corresponding versioning, serving, evaluation, and monitoring tasks without introducing hosted dependencies.

**License policy:** verify the exact software release and exact model checkpoint before adoption; model-family names do not establish checkpoint licenses. Retain the open-source software requirement and the Apache-2.0/MIT model policy. Keep software/model records distinct from source-data permissions. Record attribution, redistribution, training, and artifact-release conditions for each data asset rather than assigning one blanket license to an entire repository or source family.

## Distributed deployment on team devices

Start with a complete local Compose profile and manually assigned service hosts. For the distributed demonstration, run the coordinator and retrieval workers across at least two physical machines, using configured private-network endpoints. Keep corpus files near ingestion/storage and send bounded evidence results between workers. One request uses one capable generation host; splitting a model across devices is not required.

Designate hosts for Postgres, Ollama, and the coordinator. These are shared dependencies and potential single points of failure; multiple retrieval workers do not make the whole system hub-free or highly available. A worker loss should produce a bounded degraded result or abstention. Loss of a critical shared dependency should produce an explicit error rather than a success response with missing provenance.

Use a LAN first where available. If remote access is needed, select and test one private-network solution against actual NAT/firewall constraints. Authenticate worker calls, restrict exposed services, keep per-device credentials out of Git, and redact secrets from traces. Back up the database and permitted artifacts to another device, and perform a restore check before release.

Profile the minimum stack before setting a latency target. The inspected development machine has approximately 16 GB RAM and an RTX 3050 laptop GPU with 6 GB VRAM; this does not establish the capacity of the team fleet. Record RAM/VRAM peaks, model size and quantization, generation length, model residency, and CPU/GPU placement. Run ingestion and optional training separately from interactive serving when they compete for resources.

**Optional HA correction:** if k3s with embedded etcd is later adopted, use a supported odd-sized server membership of at least three nodes. Three configured etcd members require two available members for quorum. Joining a worker does not automatically promote it to a control-plane server or move server membership when another machine leaves. Database failover has its own configuration and availability requirements; do not apply the etcd quorum rule to Postgres. See the [k3s embedded-etcd guidance](https://docs.k3s.io/datastore/ha-embedded) and [server/agent architecture](https://docs.k3s.io/architecture).

## Core architecture and evidence contracts

Use one Python package with shared Pydantic contracts. PostgreSQL holds both vector retrieval data and structured assertions; a separate property-graph database is unnecessary for the initial corpus.

| Record | Required information |
| --- | --- |
| Source | Stable source ID, title, edition/version, origin URL, acquisition date, checksum, languages/scripts, permissions, and permitted uses |
| Passage | Source ID, stable passage ID, original text, retrieval-normalized text, exact chapter/verse or page/section anchor, and parsing/OCR provenance |
| Entity and alias assertion | Canonical medicinal-entity ID, source-backed aliases, language/script, candidate botanical relationships, confidence/status, and provenance |
| Structured fact | Subject entity, predicate, value/object, relevant context such as plant part, source snapshot, exact entry/field locator, and evidence category |
| Finding | Worker role, retrieved passage/fact IDs, source locators, scores, entity candidates, and any limitations or conflicting assertions |
| Claim | Atomic factual statement, cited evidence IDs, passage-span or structured-entry references, verification decisions, and conflict status |
| Trace event and run | Run ID, ordered event ID, state, worker identity, timestamps/durations, outcome/error, corpus/config/model identities, cache status, and emitted claims |

These are implementation requirements, not claims that a database schema already exists. Enforce source and evidence references in database constraints and input validation. Keep original text and its anchors immutable within a corpus snapshot. Citation character offsets refer to the preserved passage, not to a transliterated or normalized retrieval form. Page images are linked when available and permitted; do not invent verse numbering where only page-level anchors have been validated.

### Bounded coordinator

The query path is `resolve entities -> plan lookups -> retrieve concurrently -> reconcile findings -> synthesize claims -> verify -> return outcome`. Emit and persist trace events as each stage runs; the dashboard consumes the same events through SSE.

- Resolve mentions to supported canonical entities or candidate sets. Ask for clarification when ambiguity would materially change the answer; never silently choose a botanical identity.
- Produce a bounded plan selecting from the three worker roles and supported lookup operations. Validate any LLM-generated plan before dispatch; prevent recursive or unrestricted tool loops.
- Give the run and each worker configured deadlines and bounded result sizes. Collect successful lookups even when another worker times out. Record failures and label the result as partial when missing evidence limits coverage.
- Reconcile findings by entity, source, edition, plant part, and experimental or traditional context. Keep different contexts distinct. For a genuine conflict, present the opposing cited assertions; do not majority-vote them into a new factual claim.
- Synthesize atomic claims using only evidence IDs available to this run. Return complete, partial, needs-clarification, abstain, or error outcomes explicitly. Missing required evidence or unverifiable source support causes claim removal and, where necessary, abstention.

### Entity resolution without forced merges

A canonical medicinal entity can have multiple alias assertions and competing botanical interpretations. Keep historical concepts, accepted botanical taxa, and source-specific identifications distinguishable. Store a mapping as a provenance-bearing assertion rather than treating shared spelling or embedding similarity as proof of identity.

Begin with curated aliases and conservative candidate matching. Exact spelling may still be ambiguous. Track unresolved names and let reviewers correct assertions without rewriting original passages. A trained matching scorer is optional; automatic merge thresholds require held-out precision evidence, and uncertain candidates remain separate.

### Citation coverage and semantic faithfulness

Require every emitted factual claim to carry a valid reference to an exact preserved passage or structured entry. Deterministic checks verify that the source exists, the edition/locator is present, the referenced span or entry matches the stored snapshot, and the claim cites evidence retrieved for that run. The structural citation-coverage requirement is 100%; it is not a promise of zero hallucinations or universal factual correctness.

Evaluate semantic support separately. A matching span can still fail to entail the claim. Use a pinned local judge or NLI checkpoint only after checking it on reviewed development or independent calibration examples in the supported languages, and retain expert review and error analysis. Freeze the evaluator configuration before final testing. If translation is used for retrieval or verification, cite the original and the identified translation and record that dependency. Do not treat an unreviewed generated translation as authoritative source text.

Report claims dropped, abstentions, and answer coverage alongside faithfulness so the system cannot appear better merely by answering less. Ragas faithfulness measures consistency with retrieved context; it does not establish that the source itself is correct. See the [Ragas faithfulness definition](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/).

## Data permissions, ingestion, and snapshots

Corpus choice remains a readiness gate. GRETIL, POWO/WFO, PubChem, ChEMBL, IMPPAT, and pharmacopoeial publications are candidate sources, not preapproved datasets. Select one classical text and only the structured/pharmacopeial entries needed for the approximately 100-herb prototype after checking each asset's terms and coverage.

For a concrete caution, the [GRETIL Carakasaṃhitā selection with Āyurvedadīpikā commentary](https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_agniveza-carakasaMhitA-parts-comm.htm) identifies the 1994 Trikamji edition, covers selected portions, and declares **CC BY-NC-SA 4.0**. That header does not establish permission for every GRETIL text, an English translation, or unrestricted release of derived artifacts. Record the actual restrictions and resolve each intended use before acquisition, training, or publication. No corpus is selected by this example.

Use explicit batch commands for these stages; DVC may connect the artifact-producing stages without requiring Airflow:

1. **Acquire:** record origin, edition, scope, checksum, license/permission evidence, attribution, and allowed uses. Record original and translation permissions separately.
2. **Parse:** prefer existing machine-readable text; use OCR only where necessary. Preserve original files, page relationships, commentary boundaries, and extraction provenance.
3. **Normalize:** create retrieval forms using documented Unicode/script/transliteration rules. Never overwrite the original text or assume normalized offsets match it.
4. **Segment:** assign stable passage IDs and validate chapter/verse or page/section anchors against the selected edition.
5. **Validate:** quarantine batches missing permission evidence, source/edition metadata, usable anchors, text, or required language/script information. Reject broken references, duplicate IDs, and ambiguous merges presented as confirmed identities. Review OCR and segmentation samples before accepting a source batch.
6. **Embed and build aliases:** use the pinned pretrained model and reviewed assertions; record model and transformation versions with the artifacts.
7. **Load:** idempotently load a validated snapshot into Postgres. Verify counts and references. Database loading is an explicit side effect; a cached DVC artifact stage does not prove that a database has been populated.

A reproducible snapshot records the Git commit/tag, `dvc.lock` hash, source/artifact checksums, transformation configuration, and exact model identities. Use an approved local or member-shared DVC remote initially. Restricted artifacts remain access-controlled; public fixtures and release bundles include only material permitted for that use. Backups and any later remote storage must follow the same restrictions.

## Models, evaluation, and experiment tracking

Establish pretrained baselines before training. Choose a multilingual embedding checkpoint through a development-set comparison; BGE-M3 and multilingual-E5 remain candidates rather than assumed winners. Benchmark local generation checkpoints that meet the model license policy and fit measured hardware limits. Reranking and semantic verification are evaluated additions, not reasons to train three models immediately.

### Separate development from final evaluation

Use the planned 80–100 reviewed questions as an initial development/test collection, with separate split manifests frozen before model selection. Collect any training pairs separately. Group related questions and alias examples by medicinal entity, and keep duplicate or near-duplicate passage/translation examples out of opposing training/evaluation splits. For passage-based model training, group parallel versions of the same passage together. Document any unavoidable overlap and the generalization claim that the split supports.

Use development data for model choice, thresholds, prompts, and ablations. Keep final test questions, reference answers, and annotations out of training and selection; corpus passages remain retrievable because this is RAG. Do not repeatedly inspect the frozen test set as a nightly tuning signal. Routine regression runs use development/smoke data. A small held-out test supports a pilot study; report sample counts and uncertainty rather than implying conclusive superiority.

### Controlled comparisons

| System | Retrieval behavior | Purpose |
| --- | --- | --- |
| Dense single-vector baseline | Dense retrieval over the common source pool, with structured entries rendered as text where necessary | Required baseline against conventional vector RAG |
| Single-coordinator hybrid baseline | Lexical+dense retrieval and structured lookups over the same pool without specialized-agent planning | Separate hybrid/structured retrieval gains from agent coordination gains |
| Multi-agent system | Bounded planning and concurrent specialized retrieval over that same pool | Measure the benefit and overhead of source specialization and coordination |

Hold the corpus snapshot, entity-resolution inputs, generation model, final evidence-token budget, answer synthesis, and verification policy constant in the primary comparison. Record retrieval limits, planner calls, total tokens, and compute used; do not hide extra work performed by the multi-agent path. Evaluate concurrency separately with identical retrieval calls executed sequentially and concurrently. Additional ablations may remove one component at a time, using development data for selection.

Measure Recall@k, MRR/nDCG where relevance labels support them, citation coverage and correctness, expert-reviewed claim support, Ragas faithfulness/context metrics, answer coverage, abstention behavior, entity resolution, and conflict handling. Include answerable, ambiguous, unsupported, conflicting-source, and cross-source questions. Calibrate the local evaluation judge against expert annotations on development or independent calibration examples only. Freeze its checkpoint, prompts, and thresholds before opening the held-out test set. Report test-set expert-versus-judge agreement and language limitations without further tuning. Repeated local LLM judgments are not independent clinical validation.

For performance, report end-to-end and per-state p50/p95 latency, throughput, worker timeouts, and RAM/VRAM use. Declare hardware, network placement, concurrency, warm-up, and generation settings. Disable response caches for primary retrieval/faithfulness comparisons; measure cold and warm production paths separately. Set a realistic latency/concurrency acceptance budget from early profiling and freeze it before final evaluation. Report paired results and uncertainty for the held-out questions, including failures and abstentions.

### Conditional training and MLflow

Fine-tune an alias scorer, embedder, reranker, or NLI verifier only when error analysis identifies a concrete failure, separately permitted training data exists, and the development comparison justifies the hardware/time cost. Do not use final test questions or their annotated claim/evidence pairs for training. If pretrained models suffice, a reproducible comparison and error analysis are valid deliverables; training is not mandatory.

Log Git and corpus identities, split manifests, exact checkpoint/revision and quantization, prompts, configuration, seeds where applicable, metrics, hardware, and permitted artifacts to MLflow. Keep experiment artifacts on backed-up local/member storage initially. The runtime can load pinned artifacts without depending on an always-on tracking server.

Use MLflow model aliases/tags, for example `models:/verse-embedder@champion`, rather than deprecated registry stages. Resolve aliases at release/run setup and record the immutable model version or artifact digest because aliases can move. Model stages have been deprecated since MLflow 2.9.0; see the [official registry workflow and migration guidance](https://mlflow.org/docs/latest/ml/model-registry/workflow/). Keep a model card for each adopted checkpoint describing licensing, data, supported languages, limitations, and measured results.

## Repository, delivery, and monitoring

Keep one monorepo and create modules only as behavior needs them. Use Python 3.11 or later with one pinned tested interpreter, `uv` and a lockfile, `ruff`, `mypy`, and `pytest`. Package shared schemas and worker logic together; separate runtime processes do not require duplicated code or a Dockerfile for every module.

```text
src/ayush_rag/     # ingestion, entity matching, retrieval, workers, coordinator, verifier, API
web/              # responsive query dashboard and SSE traces
pipelines/        # batch ingestion/evaluation commands and DVC definitions
docker/           # shared app image and Compose profiles
tests/            # focused unit, integration, and mini-corpus checks
```

Use feature branches and reviewed changes. Keep credentials, large corpus files, and restricted artifacts out of Git; small permitted or synthetic fixtures may be tracked. Do not require a new Git server, container registry, or CI platform for the first release.

The local Compose profile starts the minimum application using bounded fixtures and a declared model setup. A distributed profile/configuration points to workers and Ollama on designated team devices; Compose does not itself schedule services across hosts. Offline execution requires permitted data and model artifacts to be downloaded in advance. Run MLflow and other supporting tools on demand rather than starting the full optional stack for every query.

A repeatable validation command or the repository's CI runs lint/type checks, focused tests, and a small smoke evaluation. Cover source-reference integrity, normalization/anchor preservation, ambiguous aliases, ungrounded-claim rejection, conflicts, worker timeouts, cache invalidation, and SSE ordering. Use licensed/synthetic fixtures and mocked model responses for deterministic checks; run an explicit real-model smoke demo before release. Smoke checks use development fixtures, not the frozen test set.

The dashboard shows state/worker progress, exact citations, unresolved entities, contradictions, and partial/error outcomes. Persist ordered events before emitting them, and allow SSE reconnection to replay by event ID. Check keyboard navigation, readable status/error text, and responsive layouts. A private-network demo does not require public internet exposure.

Store operational summaries in the Postgres run ledger: per-state latency, worker failures, citation/semantic-verification outcomes, abstentions, cache hits, tokens/model calls, and unresolved entity rates. Report resource use and local inference time rather than hosted-tier prices. Grafana can later read restricted SQL views with a read-only account; it is not needed to show execution traces in the application. Strip secrets from operational data and include backups and a demonstrated restore in the release checklist.

## Revised 12-week roadmap and team ownership

Evaluation design and hardware feasibility start early. A working query path precedes optional training or fleet automation. All gates below apply to the minimum application; optional infrastructure does not consume the core schedule.

| Weeks | Work | Exit gate |
| --- | --- | --- |
| 1–2 | Inventory hardware and permissions; select a small approved source slice; define evidence contracts and evaluation splits; run one grounded query through Postgres, FastAPI, and local generation | Inspectable source citation, measured resource footprint, recorded blockers, and a draft latency/concurrency budget |
| 3–4 | Ingest the selected text and approved structured entries; build the approximately 100-herb alias set; establish dense/hybrid baselines and development questions | Validated source anchors and snapshot, explicit ambiguous candidates, baseline retrieval measurements, and frozen split manifests |
| 5–6 | Add three retrieval workers, bounded planning, reconciliation, verification, abstention, and persisted events | End-to-end claim checks and successful conflict, unsupported-query, and worker-timeout scenarios |
| 7–8 | Complete the responsive SSE dashboard; deploy workers across two physical devices; profile concurrency, restore a backup, and calibrate the judge using development or independent calibration examples | Real distributed traces, degraded-worker behavior, reproducible setup, and frozen evaluator and final performance configurations/budget |
| 9–10 | Run controlled comparisons on the frozen test set; complete expert review and report expert-versus-judge agreement without further tuning; report coverage and uncertainty | Reproducible dense/hybrid/multi-agent results and error analysis, including latency and failed/abstained questions |
| 11–12 | Package publication code, permitted artifacts, model/data documentation, benchmark report, and demo instructions | A second member reproduces the demo and benchmark from the recorded versions; all release gates are resolved or the corresponding claims are explicitly limited |

Use optional fine-tuning only if independent data, development evidence, and spare capacity justify it without delaying these gates. Schedule recurring development evaluation only after the manual command is reliable; Airflow is not necessary to run it.

| Role | Primary ownership |
| --- | --- |
| Data and corpus | Source permissions/editions, ingestion, anchor validation, DVC snapshots |
| Retrieval and embeddings | Pretrained comparisons, lexical/dense retrieval, retrieval metrics, optional reranking |
| Entity resolution and structured knowledge | Curated aliases, medicinal/taxonomic assertions, ambiguity review, structured evidence |
| Orchestrator and agents | Planning, three worker roles, bounded concurrency, reconciliation, citation/semantic verification |
| Backend and infrastructure | FastAPI, shared contracts, Postgres, Valkey, Compose, private endpoints, backups and performance profiling |
| Frontend and evaluation | Responsive dashboard, SSE replay, split manifests, expert annotation coordination, benchmark/report |

These are responsibility areas, not evidence that six people or a domain expert are already available. Confirm owners and reviewer capacity in week 1; share roles as needed without adding services.

## Readiness gates, risks, and deferred work

| Gate or risk | Required action before the affected claim or release |
| --- | --- |
| Exact corpus and translation remain unselected | Record edition, coverage, permissions, source anchors, and approved redistribution/training uses before ingestion or artifact release |
| Pharmacopeial/structured source availability | Approve actual entries and terms before claiming all three agents answer real source-backed questions; fixtures prove plumbing only |
| Cross-modal contribution is unresolved | Define modality pair, alignment, and joint-evidence evaluation, or narrow the title and publication claims |
| Domain-expert availability is unconfirmed | Assign a qualified reviewer for identity mappings, question/reference quality, and claim-support assessment; label unreviewed results as a pilot |
| Team hardware and uptime are unmeasured | Inventory devices, profile the pinned local models, designate service hosts, and freeze a measured latency/concurrency budget |
| One shared host goes offline | Expose failure clearly, back up data to another device, and demonstrate restoration; do not advertise HA |
| Ambiguous entities or unsupported synthesis | Preserve candidates and source-specific assertions; request clarification, remove unsupported claims, or abstain |
| Small evaluation set or judge disagreement | Keep test data untouched during tuning, report sample sizes/uncertainty, and publish expert-versus-judge error analysis |
| Model training consumes the schedule | Retain pretrained models unless independent data and measured development gains justify training |
| Data/model changes invalidate results or caches | Version snapshots/configurations/models and include their identities in caches and run records |

**Deferred until justified:** automatic placement and failover, replicated object storage, multi-node database operation, distributed training, graph-specific storage, a private Git/CI/registry stack, extra generation providers, and dedicated embedding/reranking/NLI servers. Revisit each only with a concrete requirement, a measured bottleneck, an owner, and available time after the research/demo gates.

The first release succeeds when the bounded distributed application works on declared devices, its factual output is fully source-linked, its uncertainty and failures are visible, and the benchmark honestly measures what the architecture adds. It does not require proving that every infrastructure tool can run on a laptop fleet.
