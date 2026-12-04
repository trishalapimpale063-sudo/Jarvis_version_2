"""Curated heuristic tables: hidden assumptions, validation methods, consequence patterns,
first-principles factor lists, decomposition templates and experiment methods.

These are original, general-purpose checklists written for NEXUS. A match means "this is
worth checking", never "this is true of your case". Extend by adding rows; no code change
is required elsewhere.
"""

import re

# (category, pattern, hidden assumption, validation method)
HIDDEN = [
    ("demand", r"\b(?:customers?|users?|people|clients?|businesses|buyers|market|students|consumers|subscribers|patients|teams|companies|they)\s+(?:will|would|are going to|want to)\s+(?:happily\s+|gladly\s+|definitely\s+)?(?:pay|buy|use|adopt|switch|love|want|subscribe)"
     r"|\b(?:will|would|do)\s+(?:customers?|users?|people|clients?|students|consumers|buyers)\s+(?:pay|buy|use|adopt|subscribe)\b|\bwillingness to pay\b",
     "Target customers will pay for, or adopt, the offering.", "Problem interviews about recent, costly attempts to solve the problem, followed by a pre-order or letter of intent with honestly disclosed terms."),
    ("demand", r"\b(?:everyone|everybody|all (?:students|businesses|users|people)) (?:needs?|wants?|will)",
     "Demand is universal across the target group.", "Identify the specific segment with the most acute problem and measure its response separately."),
    ("competition", r"\bno (?:direct |real )?(?:competitors?|competition|alternatives?)\b|\bfirst mover\b|\bnobody (?:else )?(?:is|does|offers)\b|\bunique\b",
     "There are no adequate existing alternatives, including manual workarounds.", "Research existing products and the workarounds customers use today (ORACLE), then ask customers what they use."),
    ("scale", r"\b(?:will|can|should) scale\b|\bscalab\w+|\bmillions? of (?:users|customers)\b",
     "The system and the business model scale at acceptable cost.", "Load-test the bottleneck component and recompute unit costs at 10x volume."),
    ("schedule", r"\b(?:in|within) (?:\d+|a few|one|two|three|four|six) (?:days?|weeks?|months?)\b|\bquickly\b|\bby (?:next|the end of)\b|\bin no time\b",
     "The work fits the stated timeline.", "Estimate from comparable past work (reference class), list dependencies, and add an explicit buffer."),
    ("cost", r"\b(?:cheap|low[- ]cost|free|inexpensive|affordable|won'?t cost|costs? nothing|minimal cost)\b",
     "Costs, including ongoing usage and maintenance, stay low.", "Collect quotes or pricing pages and add recurring API, hosting and maintenance costs for 12 months (ATLAS)."),
    ("technical", r"\b(?:easy|simple|straightforward|trivial|quick) to (?:build|implement|integrate|add|make)\b|\bjust (?:add|build|plug|connect|use|wrap)\b",
     "The technical work is as simple as described.", "Run a time-boxed technical spike on the riskiest component (FORGE)."),
    ("reliability", r"\b(?:always|24/7) (?:available|on|online|up)\b|\bnever (?:goes )?down\b|\bwill always work\b",
     "Every dependency remains available.", "Check provider SLAs and outage history; design and test a fallback path."),
    ("causality", r"\bbecause of\b|\bcaused (?:by)?\b|\bled to\b|\bresulted in\b|\bthanks to\b",
     "The stated cause is the actual cause.", "List alternative explanations and compare against a period or group without the supposed cause."),
    ("hardware", r"\b(?:need|buy|get|upgrade|purchase)\b[^.?!]{0,40}\b(?:computer|laptop|pc|gpu|ram|hardware|server|machine)\b",
     "Hardware is the binding constraint.", "Measure CPU, RAM, disk and network during the slow operation before buying anything."),
    ("model", r"\b(?:better|bigger|smarter|more powerful|premium|stronger|expensive|faster) (?:ai )?(?:model|api|llm)\b",
     "A more capable model fixes the problem.", "Compare both models on a fixed evaluation set with the same prompts and information."),
    ("growth", r"\bviral\b|\bword of mouth\b|\bwill (?:grow|spread)\b|\bgo viral\b",
     "Growth will happen without paid acquisition.", "Measure the referral rate in a small pilot cohort."),
    ("capacity", r"\b(?:i|we) can (?:build|do|learn|handle|finish)\b|\bby myself\b|\bon my own\b|\balone\b",
     "The required skills and hours are available.", "List the required skills and weekly hours; compare with actual availability for the last month."),
    ("legal", r"\b(?:legal|allowed|permitted|no licen[cs]e|scrap(?:e|ing)|regulat\w+|compliance)\b",
     "The activity is legally permitted as planned.", "Obtain a qualified legal review; NEXUS does not provide legal advice."),
    ("savings", r"\b(?:halve|halving|cut|reduce|slash)\w*\s+(?:our |the |my )?(?:bill|costs?|spend\w*)\b|\bsave (?:us )?\d+\s?%|\bpay for itself\b",
     "The promised savings will materialise for your actual usage.", "Get a written quote priced on your real usage logs and run one representative workload as a pilot before committing (ATLAS can check the numbers)."),
    ("consensus", r"\beveryone(?: [\w ]{0,25})? agrees\b|\b(?:all|the whole) (?:the )?(?:team|experts|models|agents|board)[\w ]{0,15} agree\b|\bconsensus is\b|\bwidely accepted\b",
     "Agreement among sources reflects independent evidence.", "Check whether the agreeing sources rely on independent evidence or share one origin (same model, same article)."),
]
HIDDEN_RE = [(c, re.compile(p, re.I), a, v) for c, p, a, v in HIDDEN]
VALIDATION = {c: v for c, _, _, v in HIDDEN}
VALIDATION.setdefault("general", "Identify the cheapest observation that would show the assumption is false, and make it.")


def categorize(text: str) -> str:
    for c, rx, _, _ in HIDDEN_RE:
        if rx.search(text):
            return c
    return "general"


# Consequence patterns: (pattern, decision type, first-order, second-order effects, long-term, controls)
CONSEQUENCES = [
    (r"\b(?:add|adding|more|additional|new|ten|several|\d+)\s+(?:independent\s+|separate\s+|specialist\s+)?(?:ai\s+)?(?:agents?|services|microservices|specialists)\b|\bmicroservices?\b",
     "adding independent components",
     "Each domain gets a focused component, which may improve specialised answers.",
     ["More model calls per request, raising API cost", "Longer end-to-end latency from orchestration hops", "Integration and contract-testing work grows with every interface",
      "Components can return conflicting recommendations that must be reconciled", "Dependencies and stored data are duplicated across packages"],
     ["Maintenance load and version drift grow with the number of components"],
     ["Route to a component only when it is needed", "Per-task model-call and token budgets", "One shared protocol with contract tests", "Shared dependency environment",
      "Bounded review rounds", "Merge components that rarely change the outcome"]),
    (r"\b(?:faster|bigger|larger|more powerful|premium|stronger|better)\s+(?:ai\s+)?(?:model|llm|api)\b|\bswitch\w*\s+(?:to\s+)?(?:a\s+)?(?:new\s+|different\s+)?(?:model|provider|api)\b",
     "changing the AI model or provider",
     "Quality or latency on the targeted tasks may change.",
     ["Cost per call changes", "Dependence on network and provider availability", "Output formats may differ and break parsers", "New rate limits"],
     ["Provider lock-in; prompts and evaluations need re-tuning"],
     ["Evaluate on a fixed task set before switching", "Keep the gateway provider-neutral", "Spending caps", "Keep a fallback model"]),
    (r"\b(?:rewrite|re-write|rewriting|migrat\w+|replatform\w*|port(?:ing)? (?:it |the \w+ )?to)\b",
     "rewriting or migrating",
     "An opportunity to remove accumulated design problems.",
     ["Feature work stalls while the new version catches up", "Regressions in behaviour users rely on", "Data migration and dual running"],
     ["Two systems to maintain during the transition"],
     ["Incremental (strangler) migration", "Behavioural tests written before migrating", "Tested rollback plan"]),
    (r"\b(?:hire|hiring|recruit\w*|expand the team|add (?:engineers|developers|people|staff))\b",
     "growing the team",
     "More capacity once new people are productive.",
     ["Onboarding slows existing people at first", "Coordination overhead rises", "A fixed monthly cost starts"],
     ["Ongoing salary obligations and management needs"],
     ["Time-limited contractor trial", "Clear ownership per area", "Runway check (ATLAS)"]),
    (r"\b(?:raise|raising|increase|increasing|hike)\w*\s+(?:the\s+|our\s+|my\s+)?(?:prices?|pricing|fees?|subscription)\b",
     "raising prices",
     "Higher revenue per retained customer.",
     ["Some customers churn or downgrade", "Competitors may undercut"],
     ["Positioning shifts toward a different customer segment"],
     ["Test on new customers first", "Grandfather existing customers for a period", "Monitor churn weekly"]),
    (r"\b(?:add|adding|build|building|ship|shipping)\s+(?:a\s+|the\s+|new\s+|more\s+)?features?\b",
     "adding features",
     "A user request is addressed.",
     ["The testing and maintenance surface grows", "Interface complexity rises", "Other roadmap items are delayed"],
     ["The feature becomes a permanent support obligation"],
     ["Track usage with a removal threshold", "Release behind a feature flag"]),
    (r"\b(?:buy|buying|purchase|purchasing|upgrade|upgrading)\b[^.?!]{0,30}\b(?:computer|laptop|pc|gpu|server|hardware|ram|machine)\b",
     "buying hardware",
     "More local compute or memory.",
     ["The spend is sunk if the bottleneck was elsewhere", "Setup and migration time"],
     ["Depreciation and eventual replacement"],
     ["Measure the bottleneck first", "Prefer return windows or renting for a trial"]),
    (r"\bautomat\w+\b",
     "automating a process",
     "Less manual work per run.",
     ["Errors propagate faster without a human check", "Monitoring and maintenance become necessary"],
     ["Knowledge of the manual process fades"],
     ["Human approval for irreversible steps", "Audit log of automated actions", "Kill switch"]),
    (r"\b(?:cut|cutting|lower|lowering|reduce|reducing|drop|dropping|match|matching)\w*\s+(?:the\s+|our\s+|their\s+|its\s+)?(?:prices?|pricing)\b|\b(?:cut|lowered|dropped|slashed) (?:its |their )?prices?\b|\bmatch them\b",
     "cutting or matching prices",
     "More competitive on price for price-sensitive customers.",
     ["Margin per sale falls, so volume must rise to break even", "Competitors may cut again (a reinforcing price war)", "Customers anchor to the lower price, making later increases harder"],
     ["Positioning shifts toward price rather than value"],
     ["Compute the break-even volume increase first (ATLAS)", "Compete on a differentiator instead of price where possible", "Targeted or time-limited discounts rather than list-price cuts", "Test on one segment"]),
    (r"\b(?:cloud vendor|cloud provider|new (?:hosting )?(?:vendor|provider)|move (?:all )?(?:our |the )?(?:servers|infrastructure|data|workloads?) to)\b",
     "migrating infrastructure to a new vendor",
     "Cost and capability change to the new vendor's terms.",
     ["Migration effort and a period of dual running", "Downtime or data-transfer risk during cut-over", "New vendor lock-in and egress fees"],
     ["Your costs now depend on the new vendor's future pricing"],
     ["Pilot one representative workload first", "Written quote on real usage", "Tested rollback and data-export plan", "Privacy and security review (SENTINEL)"]),
    (r"\b(?:subscribe|subscription|saas|cloud service|move to the cloud|cloud-based)\b",
     "adopting a subscription or cloud service",
     "Capability without building it.",
     ["A recurring cost starts", "Vendor dependence", "Data leaves the device; privacy review needed (SENTINEL)"],
     ["Price changes are outside your control"],
     ["Exit plan and data export", "Usage alerts", "Privacy review before sending personal data"]),
]
CONSEQUENCE_RE = [(re.compile(p, re.I), *rest) for p, *rest in CONSEQUENCES]

# First-principles factor tables: (pattern, domain, [(factor, why it matters, measurement)], smallest experiment)
FACTORS = [
    (r"\b(?:slow|lag\w*|latency|performance|freez\w*|takes? (?:too )?long|sluggish|speed (?:it )?up|faster|powerful (?:ai )?(?:computer|laptop|pc|machine|api|model)|better hardware|more ram|"
     r"upgrade (?:my )?(?:computer|laptop|pc)|response time|improve (?:my |the |our )?(?:existing )?(?:\w+ )?(?:assistant|app|application|system|architecture))\b",
     "performance",
     [("Disk storage", "Size on disk affects free space, not speed, unless the disk is nearly full.", "Free disk space and disk active time during the slow operation (Task Manager > Performance)."),
      ("RAM", "Swapping happens only when working memory exceeds physical RAM.", "Peak memory of the process and system commit charge during the slow operation."),
      ("CPU", "Sustained high CPU indicates compute-bound or inefficient code.", "CPU utilisation per core during the slow operation."),
      ("GPU", "Matters only if models run locally on the GPU.", "Whether any model runs locally; if so GPU utilisation and VRAM."),
      ("Network latency", "Cloud model calls are bounded by network round trips and provider queues.", "Time of each external call, separated from local processing."),
      ("Model response time", "Remote model latency is outside local hardware's control.", "Time-to-first-token and total time per model call."),
      ("Duplicate dependencies", "Duplicated environments and bundled models inflate disk use, not runtime speed.", "The largest folders and duplicated packages."),
      ("Architecture", "Sequential calls, blocking I/O or repeated work add latency on any hardware.", "An end-to-end profile of one slow request (e.g. cProfile plus call timings).")],
     "Profile one representative slow request end to end, recording CPU, RAM, disk and the time of each external call. It takes about an hour and shows whether hardware is the constraint at all."),
    (r"\b(?:\d+(?:\.\d+)?\s?(?:gb|mb|tb)|disk space|storage|too big|too large|occup\w+|bloat\w*)\b",
     "storage",
     [("Duplicated environments", "Each virtual environment carries its own copy of packages.", "Size of every .venv / site-packages folder."),
      ("Model or data files", "Bundled model weights and datasets dominate size.", "The ten largest files."),
      ("Caches and logs", "Caches and logs grow without bounds unless pruned.", "Size of cache, log and temp folders."),
      ("Build artefacts", "build/, dist/ and archives are often stale copies.", "Size of build output folders.")],
     "List the 20 largest folders; most size problems resolve to two or three of them."),
    (r"\b(?:too expensive|costs? too much|reduce (?:the |my |our )?costs?|api (?:bill|costs?|spend\w*)|spending too much|over budget)\b",
     "cost",
     [("Volume", "Cost = volume x unit price; volume often grew unnoticed.", "Calls or units per day by feature."),
      ("Unit price", "Plan tier or model choice sets the unit price.", "Current price per unit for each provider used."),
      ("Waste", "Retries, duplicate calls and oversized prompts inflate spend.", "Share of calls that are retries or duplicates; average prompt size."),
      ("Value", "Some spend has no matching benefit.", "Spend per feature compared with its usage.")],
     "Break one month of spend down by feature and call type before changing providers."),
    (r"\b(?:no (?:users|customers|sales|traction)|not (?:growing|selling)|(?:low|falling|declining|flat|slow) (?:sales|revenue|growth|sign-?ups)|churn\w*|retention|traction)\b",
     "growth",
     [("Demand", "Without an acute problem, no channel converts.", "Conversion of problem interviews to pre-orders or sign-ups."),
      ("Distribution", "A good product unseen by its customers does not sell.", "Visitors or contacts per channel per week."),
      ("Value delivered", "Users leave if the product does not solve the problem.", "Activation and 30-day retention."),
      ("Pricing", "Price can block purchase or signal low value.", "Drop-off at the pricing step.")],
     "Instrument the funnel for two weeks and find the step with the largest drop-off."),
    (r"\b(?:crash\w*|bugs?|errors?|fail\w*|unstable|unreliable|keeps breaking|breaks)\b",
     "reliability",
     [("Failing component", "Failures usually concentrate in one component.", "Error logs grouped by component."),
      ("Inputs", "Specific inputs trigger the failure.", "The smallest input that reproduces it."),
      ("Dependency versions", "Upgrades change behaviour silently.", "Versions in use versus the last working state."),
      ("Resource exhaustion", "Memory, file handles or quotas run out over time.", "Resource use over a long run.")],
     "Reproduce the failure with the smallest input and capture the logs."),
]
FACTORS_RE = [(re.compile(p, re.I), *rest) for p, *rest in FACTORS]
REMEDIES = {
    "Disk storage": "free space or move data; no faster machine needed",
    "RAM": "reduce memory use (fewer resident models, streaming data) before adding RAM",
    "CPU": "optimise the hot path or move heavy work off the request path",
    "GPU": "use a remote model or a smaller local model",
    "Network latency": "parallelise independent calls, cache results, reduce round trips",
    "Model response time": "use a faster model for simple steps, stream output, shorten prompts",
    "Duplicate dependencies": "share one environment and prune caches",
    "Architecture": "parallelise independent work, cache repeated results, remove redundant calls",
    "Duplicated environments": "consolidate virtual environments",
    "Model or data files": "store large models once and reference them",
    "Caches and logs": "add retention limits and prune",
    "Build artefacts": "delete stale build output",
    "Volume": "remove unnecessary calls and add caching",
    "Unit price": "route simple tasks to cheaper models",
    "Waste": "fix retry loops and trim prompts",
    "Value": "drop spend that has no matching usage",
    "Demand": "re-test the problem with target customers",
    "Distribution": "find one channel that reaches them reliably",
    "Value delivered": "fix activation before acquisition",
    "Pricing": "test price and packaging",
    "Failing component": "isolate and fix the failing component",
    "Inputs": "validate inputs at the boundary",
    "Dependency versions": "pin versions and test upgrades",
    "Resource exhaustion": "release resources and add limits",
}
SOLUTION_FRAME = re.compile(
    r"\b(?:i|we)\s+(?:think\s+(?:i|we)\s+|probably\s+|definitely\s+|really\s+)?(?:need|must|have to|should|want to)\s+(?:to\s+)?"
    r"(?P<sol>(?:buy|get|purchase|upgrade|switch|move|rewrite|hire|add|use|migrate|replace|build)\b[^.?!\n]*|(?:a|an|more|better|new|bigger|faster|another)\s+[^.?!\n]+)"
    r"|\bthe (?:only |obvious |real )?(?:solution|answer|fix) is (?:to )?(?P<sol2>[^.?!\n]+)"
    r"|\bis it worth (?:it to )?(?P<sol3>[^.?!\n]+)",
    re.I,
)

# Decomposition templates: (pattern, name, [(id, workstream, key question, specialists, depends_on, measurable outcome)])
TEMPLATES = [
    (r"\b(?:startup|start a business|business idea|company|venture|side business|monetiz\w+|saas|go to market|product launch)\b",
     "venture",
     [("customer", "Market and customer research", "Who has the problem, how often, and what do they use today?", ["titan", "oracle"], [], "At least 10 problem interviews with target customers and a list of current alternatives"),
      ("differentiation", "Product differentiation", "Why would customers switch from what they use now?", ["titan"], ["customer"], "A differentiator that interviewed customers confirm"),
      ("technical", "Technical feasibility", "Can the core capability be built and run reliably at acceptable cost?", ["forge"], [], "A spike demonstrating the riskiest technical component"),
      ("financial", "Financial resources", "What does reaching validation cost, and how long is the runway?", ["atlas"], [], "Budget and runway estimate with stated assumptions"),
      ("security", "Security, privacy and permissions", "What data is handled and what obligations follow?", ["sentinel"], ["technical"], "A data-flow inventory with privacy requirements"),
      ("validation", "Validation experiments", "Which assumption would end the idea if false, and how can it be tested cheaply?", ["nexus", "titan"], ["customer"], "Pre-registered success criteria and recorded results"),
      ("roadmap", "Development roadmap", "Which milestones lead to a testable product?", ["chronos", "forge"], ["technical", "financial", "validation"], "Milestones with validation checkpoints")]),
    (r"\b(?:app|application|software|system|architecture|jarvis|agents?|api|platform|codebase|services?|gateway|pipeline)\b",
     "software system",
     [("requirements", "Objectives and requirements", "What must the system do, for whom, and how will success be measured?", ["nexus"], [], "Written acceptance criteria"),
      ("baseline", "Current-state measurement", "What does the system do today (latency, cost, failures, size)?", ["forge", "quantum"], [], "Baseline metrics from a fixed workload"),
      ("options", "Architecture options", "Which designs meet the requirements, and at what complexity?", ["forge"], ["requirements", "baseline"], "Two or three costed options"),
      ("security", "Security and permissions", "What can go wrong with data and permissions?", ["sentinel"], ["options"], "Threat and permission review"),
      ("resources", "Cost and resources", "What does each option cost to build and run?", ["atlas"], ["options"], "Build and run cost per option"),
      ("evaluation", "Evaluation", "How will we know the change helped?", ["quantum", "nexus"], ["baseline"], "An evaluation set with before/after results"),
      ("delivery", "Delivery plan", "In what order, with which checkpoints?", ["chronos"], ["options", "resources"], "A milestone plan with rollback points")]),
    (r"\b(?:learn|learning|study|course|exam|skill|career|certification)\b",
     "learning goal",
     [("goal", "Goal definition", "What exactly should you be able to do, by when?", ["nexus"], [], "A testable skill statement and date"),
      ("level", "Current level", "What do you already know?", ["athena"], ["goal"], "A diagnostic test result"),
      ("time", "Time and resources", "How many hours per week are really available?", ["chronos"], [], "A weekly time budget"),
      ("method", "Practice method", "Which practice gives fast feedback?", ["athena"], ["level"], "A practice plan with feedback"),
      ("measure", "Progress measurement", "How will progress be checked?", ["athena", "quantum"], ["method"], "Scheduled self-tests")]),
]
TEMPLATES_RE = [(re.compile(p, re.I), *rest) for p, *rest in TEMPLATES]
GENERIC_TEMPLATE = (
    "decision",
    [("objective", "Objective and success criteria", "What outcome counts as success, measured how?", ["nexus"], [], "A measurable success criterion"),
     ("facts", "Facts and constraints", "What is known, and what limits are fixed?", ["nexus", "oracle"], [], "A list of verified facts and hard constraints"),
     ("options", "Options", "Which realistic alternatives exist, including doing nothing?", ["nexus"], ["objective"], "At least three options"),
     ("evaluation", "Evaluation", "How do the options compare on the criteria?", ["nexus"], ["options", "facts"], "A comparison with explicit criteria and weights"),
     ("risks", "Risks", "What could go wrong with the preferred option?", ["nexus"], ["evaluation"], "A risk register with mitigations"),
     ("validation", "Validation", "What small test would confirm the choice?", ["nexus"], ["evaluation"], "A defined experiment with success criteria")],
)

# Experiment methods by unknown category: (method, typical cost, ethical note)
EXPERIMENTS = {
    "demand": ("Problem interviews (5-10), then a pre-order or letter of intent with honest terms", "a few hours per interview; no build", "Tell participants the product is not built yet; no fake testimonials or hidden charges."),
    "competition": ("Desk research of existing products plus asking interviewees what they use today", "1-2 days", "Use public information only."),
    "technical": ("Time-boxed spike that builds only the riskiest component", "1-5 days of engineering", ""),
    "scale": ("Load test of the bottleneck component at 10x expected volume", "1-3 days", ""),
    "hardware": ("Profile a fixed workload while recording CPU, RAM, disk and network", "about an hour", ""),
    "model": ("Fixed evaluation set run against each option with the same model, prompts and information access; blind scoring with a rubric", "a day to build the set, then API cost per run", ""),
    "cost": ("Collect quotes or one month of usage logs and compute the full monthly cost", "a few hours", ""),
    "savings": ("Price one month of real usage on the new offer and run one representative workload as a pilot", "a few hours plus a short pilot", ""),
    "schedule": ("Estimate from three comparable past tasks and compare with the plan", "an hour", ""),
    "growth": ("Small pilot cohort with tracked referral and retention", "2-4 weeks", "Obtain consent for any tracking."),
    "capacity": ("Track actual available hours for two weeks before committing", "two weeks of logging", ""),
    "reliability": ("Fault-injection test of the dependency with the fallback enabled", "1-2 days", ""),
    "causality": ("Compare against a control period or group without the supposed cause", "depends on data availability", ""),
    "legal": ("Qualified legal review of the specific plan", "professional fee", "NEXUS does not provide legal advice."),
    "consensus": ("Trace each agreeing source to its underlying evidence", "an hour", ""),
    "general": ("Smallest observation that would change the decision", "as small as possible", ""),
}
