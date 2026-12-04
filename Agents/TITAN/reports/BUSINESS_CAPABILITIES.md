# Business capabilities

State key: **Implemented** = deterministic, tested, works offline. **Model-assisted** = needs a model gateway; outputs are labelled hypotheses. **Adapter-dependent** = needs a host research adapter (ORACLE) or files.

## A. Business idea validation — Implemented

`business_idea_validator` rates thirteen dimensions from the brief: problem severity, target customer, existing alternatives, willingness to pay, differentiation, technical feasibility, market demand, distribution, operational complexity, startup resources, competitive pressure, regulatory considerations and commercial uncertainty. Each dimension is `evidenced`, `stated`, `weak`, `unknown` or `concern`, with a reason.

- Evidence strength is ordered: payments, preorders and letters of intent are behavioural evidence; five or more interviews, usability tests or a counted waitlist are weaker; surveys and search interest weaker still; social-media popularity and anecdotes are flagged as not demonstrating demand.
- Specific concerns: customers described as "everyone" or "small businesses"; no alternatives named; differentiation that is only "AI-powered", "cheaper" or "better"; passive-only channels ("viral", "word of mouth"); costs exceeding budget (computed); regulated-sector keywords; complex operations; few weekly hours for a service business; five or more competitors.
- Overall verdict is one of *Insufficient information*, *Weak*, *Unvalidated*, *Promising but unproven*. TITAN never says an idea is viable; the strongest verdict states that profitability is not established.
- Up to six validation experiments, ordered by commercial risk, and clarifying questions for missing customer, problem or resources.

`opportunity_comparator` runs the same assessment for two to six opportunities and compares evidence profile, founder skill gaps, capital versus budget and technical complexity. It ranks evidence and fit, never profitability.

## B. Market intelligence — Implemented (calculation) / Adapter-dependent (data)

`market_sizing_calculator` computes TAM, SAM and SOM top-down, bottom-up (customers × purchase frequency × price per segment, serviceable segments flagged) or across named scenarios. Every result discloses geography, reference date, period, methodology, input provenance and assumptions. Inputs without citations make the result `hypothetical` and the finding is labelled `[Assumption]`. Claimed figures are recomputed (a mismatch fails verification); SOM above a review share of SAM (default 5%) is flagged.

Industry analysis, trends and segmentation data require evidence: supplied documents or the research adapter. TITAN grades that evidence (date, authority, bias, methodology, consistency). Without it, TITAN says live research was not performed and suggests ORACLE. TITAN supplies no market figures of its own.

## C. Competitor intelligence — Implemented

`competitor_comparison_builder` produces a capability and price matrix (yes / claimed / no / unknown) for direct, indirect and alternative competitors, separates documented capabilities from marketing claims, flags observations older than the host freshness limit and "documented" features without a URL, identifies features no competitor documents (possible differentiation, still to be validated) and features every direct competitor documents (table stakes), and records customer feedback with its count. Only public, caller-supplied observations are used; TITAN does not visit sites.

## D. Customer intelligence — Implemented

`customer_segmentation_assistant`:
- `segment`: segments labelled evidence-based or hypothesis, pains with evidence type and count, Jobs-to-be-Done statements, a journey (awareness, consideration, purchase, switching, adoption barriers) with gaps, and a draft ICP ranked by evidenced pains and reachability.
- `discovery_plan`: voluntary interviews (past behaviour, no pitching), surveys after interviews, truthful landing pages, prototype feedback, demonstrations and usability tests, each with a success signal and ethics notes. TITAN never writes interview answers, testimonials or survey responses.

## E. Business model architect — Implemented

`business_model_analyzer`:
- `canvas`: Business Model Canvas or Lean Canvas blocks; empty blocks; consistency checks (subscription without an ongoing relationship, "free" as the only revenue stream, people in resources but no cost structure, generic value propositions, copyable "unfair advantages").
- `compare`: service, subscription, SaaS, marketplace, transaction, licensing and freemium screened against stated skills, hours and facts (recurring need, protectable IP, marginal cost, inventory), with cash timing, build effort, main risk and metrics for each. Financial projections are delegated to ATLAS.

## F. Product strategy — Implemented

`product_prioritization_calculator`: RICE (reach × impact × confidence ÷ effort, with estimate basis and a high-confidence warning for team estimates), ICE, MoSCoW (must-have effort share against the DSDM ~60% guideline, must-haves not linked to a hypothesis), impact-effort quadrants, and positioning statements checked for generic terms and missing proof. TITAN never invents reach, impact, confidence or effort; illustrative inputs are labelled.

## G. Marketing and growth — Implemented (metrics) / Model-assisted (strategy text)

`marketing_metric_calculator`: conversion rate, CAC, simple LTV, LTV:CAC with payback, churn, retention (excluding new customers), ROAS with break-even ROAS, funnel step conversion, two-proportion A/B sample size and test duration, and channel CAC comparison. Each result includes its definition as an assumption. Channel and launch strategy text comes from knowledge notes, the roadmap's controlled-launch phase and model synthesis. TITAN never buys ads, publishes, or sends messages, and refuses fake reviews, undisclosed endorsements, dark patterns and hidden fees.

## H. Pricing — Implemented

`pricing_scenario_calculator`: cost-plus (markup and resulting margin), value-based (economic value to customer and a capture range), competitor-based (min/median/max of comparable observations only, staleness and missing-URL flags, proposed price position), tiered (per-tier and blended margin), discount (required volume increase d/(m−d)), price sensitivity (break-even volume per price point; profit only where the caller supplies volumes), freemium (net contribution and break-even conversion) and willingness-to-pay evidence grading (behavioural vs stated vs reference vs guess). Every pricing result states that an optimal price cannot be established without purchase evidence.

## I. Strategic frameworks — Implemented

`strategic_framework_generator`: SWOT (vague and misplaced entries flagged), PESTLE (unassessed categories flagged as not assessed, not as "none"), Five Forces, value chain, Ansoff (standard quadrant and relative risk), VRIO (standard classification), scenario planning (2×2 matrix and stress-test prompts), opportunity cost and weighted decision matrices (normalised weights, tie margin, equal-weight and heaviest-criterion sensitivity). The workflow suggests at most three frameworks matched to the objective instead of applying all of them. `business_risk_evaluator` scores likelihood × impact, bands and ranks risks and flags unmitigated high risks.

## J. Opportunity discovery — Implemented (comparison) / Model-assisted (idea generation)

Supplied opportunities are compared by `opportunity_comparator`. Generating new opportunity ideas from scratch needs a model (labelled hypotheses) or research evidence; TITAN does not treat popularity as demand and does not claim profitability.

## K. Execution roadmap — Implemented

`roadmap_generator`: phases 1–7 (problem discovery, customer validation, prototype, MVP, controlled launch, evaluation, scaling) starting from the stated stage. Each phase has an objective, deliverables, success metric (threshold set by the founder), checkpoint, dependency, spending note, indicative effort converted to weeks from weekly hours, stop criteria and an alternative. Scaling is gated on behavioural evidence. The plan checks the timeline against available months, offers zero-budget alternatives, notes that real-world commitments need explicit authorisation (and a parent or guardian where the founder is below the age of legal capacity) and suggests CHRONOS for scheduling and ATLAS for costs.

## Deterministic calculators (requirement 19)

Revenue scenarios, conversion rate, gross margin, contribution margin, CAC, LTV, retention, churn, market share, market sizing, break-even quantity, growth rate and CAGR, RICE, weighted decision matrices and scenario comparisons are all implemented with decimal arithmetic and unit, denominator, currency and range validation. Break-even, gross margin and growth rate are tested to agree with ATLAS's implementations.

## Natural-language input

Questions such as "Calculate CAC with marketing spend of INR 50000 and 25 new customers", "gross margin with revenue of USD 800 and COGS of USD 600", "growth rate from 120 to 150" and the equivalent for conversion rate, churn, ROAS, contribution margin, break-even and market share are parsed directly. Missing inputs return `needs_clarification` naming the missing values. Everything else uses `context.brief` or typed `context.steps`.

## Collaboration

Delegation suggestions (at most four per task, `no_delegation` constraint respected): ATLAS for cash flow, projections, funding and costs; ORACLE for current market and competitor evidence; FORGE for technical feasibility; NEXUS for independent critique of high-stakes decisions; QUANTUM for statistical analysis; MUSE for branding and presentation; SENTINEL for privacy and data protection; CHRONOS for scheduling; ATHENA for academic material. JARVIS decides whether to act on them.
