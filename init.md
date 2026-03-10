````md
# init.md

# Hidden Context Discovery Agent Architecture
A generic architecture spec for building an agent system that does **not merely explain visible data**, but **discovers latent context hidden behind surface signals**.

---

## 0. Purpose

This document defines the architecture for a **Hidden Context Discovery Agent**.

This system is **not** a traditional RAG chatbot, **not** a simple report generator, and **not** a plain multi-agent summarization pipeline.

Its purpose is to:

- collect heterogeneous surface signals
- detect structural tension, anomaly, contradiction, or hidden linkage across them
- generate hypotheses about latent context
- test those hypotheses with targeted retrieval and reasoning
- identify weak links, trigger conditions, and propagation paths
- translate the result into actionable insight for users

In short:

> This system should explain **what is likely hidden behind the visible signals**, not just repeat what is already visible.

---

## 1. Core Philosophy

### Conventional systems
Most chatbot / RAG / summarization systems work like this:

- retrieve relevant documents
- summarize them
- answer the user

That structure is good at:
- finding explicit facts
- synthesizing written information
- answering known questions

But it is weak at:
- discovering hidden structure
- identifying indirect causality
- surfacing weak links
- detecting latent pressure or structural fragility
- connecting signals that are not explicitly linked in text

---

### This architecture
This system should instead work like this:

- observe surface signals
- detect unusual combinations, tension, or contradiction
- generate hidden-context hypotheses
- test hypotheses via targeted retrieval and structured reasoning
- identify trigger thresholds and propagation paths
- notify the user with a condition-based structural interpretation

In short:

```text
Observe -> Detect Tension -> Hypothesize Hidden Context -> Test -> Map Trigger/Propagation -> Inform
````

---

## 2. What This System Is

This system is best described as a:

* **Latent Context Discovery System**
* **Hidden Structure Discovery Agent**
* **Latent State Inference Agent**
* **Structural Risk / Opportunity Discovery Agent**

Depending on domain, the hidden context may be:

* market positioning structure
* organizational bottlenecks
* operational fragility
* hidden incentives
* policy constraints
* cross-document contradiction
* systemic leverage
* weak links in a process
* latent causal chain
* pre-failure pressure accumulation
* opportunity pockets not explicitly stated in source materials

---

## 3. What This System Is NOT

This system should **not** be designed as:

### 3.1 Plain RAG

Bad pattern:

* retrieve chunks
* summarize chunks
* answer question

Why insufficient:

* only works well for explicit information
* weak at cross-signal hidden meaning
* weak at implicit structure discovery

---

### 3.2 Plain report-writing multi-agent system

Bad pattern:

* sub-agent A writes macro report
* sub-agent B writes news report
* sub-agent C writes market report
* final agent merges reports

Why insufficient:

* creates parallel specialized summaries
* often misses hidden relationships **between** reports
* tends to produce "smart generalist" output rather than real structural insight

---

### 3.3 Static expert-rule engine only

Bad pattern:

* predefine every interpretation framework in advance

Why insufficient:

* real-world problem space is too wide and deep
* impossible to predefine all possible hidden-context schemas
* system must dynamically create viewpoints and hypotheses

---

## 4. Core Design Goal

The primary goal is:

> Given multiple surface signals, infer a plausible hidden structure that best explains them, then validate or refute that structure.

This means the system must optimize for:

* cross-signal synthesis
* anomaly/tension detection
* latent hypothesis generation
* targeted evidence expansion
* weak-link discovery
* trigger-level discovery
* propagation-path reasoning
* uncertainty-aware communication

---

## 5. General Processing Stages

---

### Stage 1. Surface Signal Collection

Collect heterogeneous observable signals relevant to the question or environment.

Examples of surface signals:

* documents
* articles
* reports
* logs
* metrics
* time series
* prices
* event streams
* user behavior
* code changes
* issue tickets
* transcripts
* announcements
* public commentary
* metadata

Important principle:

* do **not** only collect more data
* collect **different kinds of signals**
* hidden context usually emerges from **relationships across heterogeneous signals**

---

### Stage 2. Tension / Anomaly Detection

The system should look for:

* unusual combinations of signals
* deviation from expected relationships
* contradictions across sources
* timing inconsistencies
* crowding patterns
* asymmetric movement
* hidden dependency hints
* overconcentration
* unexplained persistence
* compression of fragility behind apparent stability

Questions to ask:

* What combination here looks unusual?
* What expected relationship appears broken?
* Which signals do not fit the default explanation?
* Are multiple sources implying the same hidden force indirectly?
* Is there a structural tension that is not explicitly named?

This stage is not about answering yet.
It is about identifying **where deeper structure may exist**.

---

### Stage 3. Hidden Context Hypothesis Generation

After tension is detected, the system should generate candidate hidden-context hypotheses.

A hypothesis may describe:

* a hidden common cause
* a weak link
* a latent constraint
* a crowded structure
* an incentive misalignment
* a bottleneck
* a cascading failure path
* a dependency chain
* a leverage build-up
* a fragility hidden under surface calm
* a non-obvious opportunity emerging from structural mismatch

Important:

* output here is **not final answer**
* output is a ranked set of hypotheses

Each hypothesis should include:

* hypothesis statement
* why it explains the observed signal combination
* what evidence would support it
* what evidence would refute it
* what additional data should be searched

---

### Stage 4. Targeted Evidence Expansion

Once a hypothesis is generated, retrieval should become **hypothesis-driven**.

This is critical.

Do **not** keep retrieving general relevant information forever.

Instead:

* retrieve evidence specifically to support or reject the current hypothesis
* search for threshold clues
* search for historical analogues
* search for contradicting evidence
* search for hidden dependency data
* search for corroborating cross-source signals

This stage should answer:

* what data would make this hypothesis stronger?
* what data would falsify it?
* which missing variable matters most?
* where is the likely weak link?
* what threshold or condition matters?

---

### Stage 5. Weak Link / Trigger / Propagation Mapping

Once a hypothesis is partially validated, the system should map:

* weakest point
* trigger condition
* threshold region
* propagation direction
* first-order consequence
* second-order consequence
* possible spread path
* scope of impact
* time horizon
* confidence level

This is one of the most important stages.

Users do not only need:

* "what is hidden"

They need:

* "where it breaks"
* "what triggers it"
* "what happens next"
* "what to monitor"

---

### Stage 6. User Translation

The final output should not be a raw reasoning dump.

It should be translated into a usable structure like:

* **Visible surface signals**
* **Hidden context hypothesis**
* **Why this hidden context better explains the observations**
* **Weakest point / leverage point**
* **Trigger conditions / threshold values**
* **Propagation path**
* **What to monitor next**
* **Confidence level**
* **What would invalidate this view**

This gives the user:

* structure
* conditions
* monitoring guidance
* uncertainty boundaries

---

## 6. Theoretical Framing

This system can be framed as:

### 6.1 Latent state inference

Observed data = surface signals
Hidden context = latent state

The system infers latent state from observations.

---

### 6.2 Structural hypothesis engine

The system does not merely answer questions.
It constructs explanatory structures, then tests them.

---

### 6.3 Weak-link discovery engine

Many valuable insights are not about average conditions, but about:

* fragility
* bottlenecks
* asymmetric exposure
* critical thresholds
* non-linear break points

So the system should prefer discovering:

* where the structure is weakest
* where a small shock creates large impact
* where hidden pressure has accumulated

---

## 7. Generic Agent Architecture

The architecture should include the following roles.

---

### 7.1 Main Orchestrator Agent

Responsibilities:

* understand user question or monitoring goal
* decide whether hidden-context discovery is needed
* initialize exploration plan
* dynamically create viewpoint-specific sub-agents if needed
* manage stage transitions
* decide when hypothesis confidence is sufficient
* decide whether to continue exploration or stop

This is not just a router.
It is a **governor**.

---

### 7.2 Signal Collector Agent

Responsibilities:

* collect heterogeneous surface signals
* normalize data format
* group by source/time/topic/entity
* produce a structured signal bundle

Outputs may include:

* source summary
* key entities
* observed facts
* time markers
* relevance rationale

---

### 7.3 Tension Detector Agent

Responsibilities:

* compare signals across sources
* detect contradiction, anomaly, unusual co-movement, unexplained change, missing expected link
* identify candidate "high tension zones"

Outputs:

* tension statements
* anomaly score
* why the pattern is interesting
* candidate latent variables implied

---

### 7.4 Hypothesis Generator Agent

Responsibilities:

* transform anomalies/tension into candidate hidden-context hypotheses
* rank hypotheses
* articulate explanatory logic
* define testable implications

Outputs:

* hypothesis list
* supporting rationale
* required validation evidence
* refutation criteria
* priority score

---

### 7.5 Hypothesis Tester Agent

Responsibilities:

* perform targeted retrieval and reasoning for each hypothesis
* search for support and contradiction
* identify missing variables
* refine or discard weak hypotheses

Outputs:

* supported / unsupported / unresolved status
* supporting evidence
* refuting evidence
* unresolved gaps
* confidence update

---

### 7.6 Weak Link Finder Agent

Responsibilities:

* identify the most fragile point in the structure
* identify thresholds, overloaded nodes, concentrated dependencies, latent bottlenecks

Outputs:

* weak link description
* why it is weak
* threshold candidates
* failure implications

---

### 7.7 Propagation Mapper Agent

Responsibilities:

* map what happens if the weak link breaks
* identify first-order and downstream effects
* map propagation direction and sequence

Outputs:

* trigger chain
* affected domains/entities
* likely propagation order
* time horizon
* uncertainty flags

---

### 7.8 Translator / Notifier Agent

Responsibilities:

* convert internal reasoning into user-facing actionable explanation
* preserve uncertainty
* avoid overclaiming
* express conditions clearly

Outputs:

* concise structural insight report
* notification rules
* monitoring variables
* scenario explanation

---

### 7.9 Critic / Validator Agent

Responsibilities:

* challenge the current hidden-context hypothesis
* check for overfitting
* check whether alternate explanations were ignored
* detect unjustified certainty
* identify unsupported jumps

This layer is mandatory.

Without it, the system risks becoming a "plausible narrative generator."

---

## 8. Dynamic Sub-Agent Creation

Because reality is too broad for fully pre-defined interpretation schemas, the system should support **dynamic sub-agent generation**.

However:

> Dynamic perspectives are allowed.
> Governance rules must remain fixed.

### Fixed layer

These must stay stable:

* stage structure
* evidence format
* confidence policy
* claim boundaries
* hypothesis validation rules
* uncertainty representation
* stop criteria

### Dynamic layer

These may change per task:

* viewpoint types
* hypothesis families
* domain-specific search prompts
* validation focus
* threshold candidates
* propagation patterns

Example dynamic sub-agents:

* policy-pressure observer
* dependency-chain mapper
* crowding-risk analyzer
* contradiction finder
* weak-link explorer
* hidden incentive analyzer
* structural bottleneck mapper

---

## 9. Output Data Contracts

To avoid vague text-only reasoning, each internal agent should produce structured outputs.

---

### 9.1 Signal Bundle Schema

```json
{
  "signals": [
    {
      "signal_id": "string",
      "source_type": "news|log|metric|document|market_data|code|other",
      "source_ref": "string",
      "timestamp": "ISO8601",
      "entities": ["string"],
      "observed_fact": "string",
      "confidence": 0.0,
      "notes": "string"
    }
  ]
}
```

---

### 9.2 Tension Schema

```json
{
  "tensions": [
    {
      "tension_id": "string",
      "signals_involved": ["signal_id"],
      "description": "string",
      "tension_type": "contradiction|anomaly|unexpected_cooccurrence|missing_link|timing_mismatch|other",
      "interesting_because": "string",
      "priority": 0.0
    }
  ]
}
```

---

### 9.3 Hypothesis Schema

```json
{
  "hypotheses": [
    {
      "hypothesis_id": "string",
      "statement": "string",
      "explains": ["tension_id"],
      "supporting_logic": "string",
      "support_needed": ["string"],
      "refutation_signals": ["string"],
      "priority": 0.0,
      "status": "candidate|supported|weak|rejected|unresolved"
    }
  ]
}
```

---

### 9.4 Weak Link Schema

```json
{
  "weak_links": [
    {
      "weak_link_id": "string",
      "description": "string",
      "related_hypothesis_id": "string",
      "why_fragile": "string",
      "threshold_candidates": ["string"],
      "impact_if_triggered": "string",
      "confidence": 0.0
    }
  ]
}
```

---

### 9.5 Propagation Schema

```json
{
  "propagation_paths": [
    {
      "path_id": "string",
      "trigger": "string",
      "first_order_effect": "string",
      "second_order_effect": "string",
      "downstream_targets": ["string"],
      "time_horizon": "immediate|short|medium|long",
      "confidence": 0.0
    }
  ]
}
```

---

### 9.6 Final Insight Schema

```json
{
  "surface_summary": "string",
  "hidden_context": "string",
  "best_explanation": "string",
  "weakest_point": "string",
  "trigger_conditions": ["string"],
  "propagation_path": ["string"],
  "monitor_next": ["string"],
  "confidence_level": "low|medium|high",
  "invalidators": ["string"]
}
```

---

## 10. Confidence and Claim Policy

This system must never present hidden-context hypotheses as guaranteed fact unless directly confirmed.

Use these categories:

### Confirmed Fact

* explicitly supported by reliable source/data

### Strong Inference

* not directly stated, but strongly supported by multiple consistent signals

### Weak Inference

* plausible but insufficiently validated

### Unresolved

* interesting hypothesis, but evidence is insufficient

### Rejected

* evidence contradicts the hypothesis

---

### Mandatory output discipline

Every final insight should separate:

* observed fact
* inferred structure
* uncertain assumptions
* invalidation conditions

This is essential to avoid hallucinated structural narratives.

---

## 11. Retrieval Policy

Retrieval should happen in two modes.

---

### 11.1 Exploratory Retrieval

Used early to collect diverse surface signals.

Goal:

* maximize signal diversity
* detect possible tension zones

---

### 11.2 Hypothesis-Driven Retrieval

Used after candidate hidden contexts are generated.

Goal:

* find specific support/refutation evidence
* identify thresholds and weak links
* refine confidence

Important:

* do not keep retrieving broadly after hypothesis generation
* switch to targeted evidence expansion

---

## 12. Reasoning Policy

The model should not be prompted to simply summarize.

Prompts should force it to ask:

* Why is this signal combination unusual?
* What hidden structure would best explain these observations together?
* What is the most plausible weak link?
* Which variable matters more than the obvious one?
* What evidence would falsify this interpretation?
* What threshold would convert this from latent risk/opportunity into realized outcome?
* If this hidden structure is real, what propagates next?

This is a **discovery prompt family**, not a summarization prompt family.

---

## 13. Generic Execution Flow

```text
1. User query or monitoring target arrives
2. Main orchestrator determines whether hidden-context mode is needed
3. Signal collector gathers heterogeneous surface signals
4. Tension detector identifies unusual combinations / contradictions / anomalies
5. Hypothesis generator produces hidden-context hypotheses
6. Hypothesis tester retrieves targeted evidence and updates hypothesis status
7. Weak link finder identifies the most fragile point or leverage point
8. Propagation mapper estimates what happens if that point is triggered
9. Critic challenges overconfidence / unsupported jumps
10. Translator produces user-facing structural insight report
11. Optional notifier sets monitoring rules / thresholds
```

---

## 14. Stop Criteria

The system should stop exploration when one of the following is true:

* a strong enough hidden-context hypothesis is supported
* additional retrieval mostly produces redundant evidence
* hypothesis remains unresolved and evidence quality is insufficient
* critic determines current confidence is too low for stronger claim
* time/cost budget reached with diminishing insight return

The system should prefer:

* partial but honest insight
  over
* overconfident synthetic narrative

---

## 15. Generic Prompt Design Principles

---

### 15.1 Signal collector prompt style

Focus:

* collect heterogeneous facts
* avoid early interpretation
* normalize source observations

---

### 15.2 Tension detector prompt style

Focus:

* identify what does not fit expected baseline
* detect conflict, anomaly, unusual alignment, absence of expected confirmation

---

### 15.3 Hypothesis generator prompt style

Focus:

* propose a hidden structure
* explain why it unifies multiple observed tensions
* define how it can be tested

---

### 15.4 Hypothesis tester prompt style

Focus:

* search for evidence that would specifically support or refute the hypothesis
* do not re-summarize everything

---

### 15.5 Weak link prompt style

Focus:

* identify the most fragile node, threshold, or overloaded dependency
* ask "where does this break first?"

---

### 15.6 Propagation prompt style

Focus:

* ask "if this breaks, what gets hit next?"
* map first-order vs downstream consequences separately

---

### 15.7 Translator prompt style

Focus:

* communicate the hidden context clearly
* use condition-based language
* avoid inflated certainty
* preserve monitoring guidance

---

## 16. Domain Portability

This architecture should be reusable across domains.

---

### Market analysis

Hidden context examples:

* crowding
* leverage build-up
* weak liquidity node
* forced unwind path
* hidden correlation regime

---

### Business / company analysis

Hidden context examples:

* non-obvious profit driver
* internal constraint
* overstated narrative vs real bottleneck
* dependency risk
* hidden unit economics fragility

---

### Operations / incident analysis

Hidden context examples:

* latent dependency failure
* bottleneck node
* cascading failure path
* backlog pressure accumulation
* hidden config coupling

---

### Security analysis

Hidden context examples:

* pre-attack pattern
* privilege escalation weak point
* hidden trust boundary issue
* misconfiguration chain

---

### Organizational analysis

Hidden context examples:

* invisible decision bottleneck
* misaligned incentives
* hidden ownership vacuum
* communication failure chain

---

## 17. Anti-Patterns

Avoid these mistakes.

---

### Anti-pattern 1

"Retrieve more and summarize harder"

Problem:

* volume does not create hidden insight

---

### Anti-pattern 2

"Make many expert agents and merge their reports"

Problem:

* often produces parallel summaries
* misses cross-report hidden structure

---

### Anti-pattern 3

"Assume the first plausible narrative is correct"

Problem:

* latent-context discovery always needs criticism and refutation path

---

### Anti-pattern 4

"Convert every inference into hard certainty"

Problem:

* hidden-context reasoning is probabilistic and conditional by nature

---

### Anti-pattern 5

"Let agents return only free-form text"

Problem:

* impossible to compare, validate, rank, or propagate reasoning consistently

---

## 18. Minimum Viable Implementation

If building v1, start with this minimal stack:

* 1 main orchestrator
* 1 signal collector
* 1 tension detector
* 1 hypothesis generator
* 1 hypothesis tester
* 1 weak link finder
* 1 critic
* 1 translator

Even a minimal implementation must include:

* structured intermediate outputs
* explicit hypothesis status
* confidence labeling
* invalidation conditions

Do **not** ship a v1 that only does:

* retrieval
* summarization
* final answer generation

That is not this architecture.

---

## 19. Success Criteria

A good output from this system should make the user feel:

* "I had the facts, but I had not seen this hidden structure."
* "This explains multiple signals better than the surface story."
* "Now I know what weak point matters."
* "Now I know what threshold to watch."
* "Now I know what would happen next if this becomes real."
* "I also know how certain or uncertain this view is."

If the output only feels like:

* a polished summary
* a general explanation
* a safe overview
* a better paragraph generator

then the system failed its real purpose.

---

## 20. Final Definition

This architecture can be summarized as:

> A multi-stage agent system that detects structural tension across heterogeneous surface signals, generates and tests hypotheses about latent hidden context, identifies weak links and trigger conditions, maps propagation paths, and communicates the resulting structural insight to the user with explicit uncertainty boundaries.

Short version:

> **Not a surface-data explanation engine, but a hidden-context discovery engine.**

---

```
```
