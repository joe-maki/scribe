# Mitigations for unfaithful LLM summaries and syntheses: what has measured evidence

Scope note (researcher, 2026-12-14): sources span 2019–2026. Several 2026 arXiv preprints below (claim smoothing, certainty distortion, highlighting study, cross-model review) were read through a summarizing web fetch, not from the PDF tables directly. Their numbers are as reported by that fetch; re-check the tables before quoting them in a decision document. "Measured" = an experiment with numbers; "guidance" = recommendation without reported effect sizes.

## 1. Claim decomposition + verification (FActScore, SAFE, MiniCheck, VeriScore): what they catch, and do they catch framing/scope/hedging errors?

### Takeaway
Decompose-then-verify pipelines are built and validated to catch atomic, checkable factual errors (wrong entity, number, unsupported fact). The validation papers report no measure of hedge loss, scope broadening or omission. The decomposition step can itself hide context errors: facts that are true in isolation but false or misleading in context. Scores also shift with how claims are split. Purpose-built "smoothing"/certainty metrics (2026) suggest that framing errors need a separate check against the evidence, not atomic-fact support.

### Cited Findings
- **SAFE (Wei et al., Google DeepMind, NeurIPS 2024).** An LLM splits a long answer into facts, makes each self-contained, checks relevance, then verifies each with Google Search. On ~16k facts it agreed with crowdsourced human labels 72% of the time. On 100 sampled disagreements SAFE was right 76% of the time and humans 19%. It cost more than 20x less than human annotators. — [Wei et al. 2024, arXiv 2403.18802](https://arxiv.org/html/2403.18802v1)
- **VeriScore (Song, Kim & Iyyer, Findings EMNLP 2024)** extracts only "verifiable claims", not every unit as FActScore/SAFE do. Humans judged its claims more sensible across 8 long-form tasks. It criticizes SAFE: the relevance check "unexpectedly removes verifiable claims" and the revision and relevance steps add cost. — [Song et al. 2024, ACL Anthology](https://aclanthology.org/2024.findings-emnlp.552/)
  - Implication: what counts as a "claim" is a design choice. Evaluative or interpretive sentences ("this is the strongest lever") may be dropped as "unverifiable", which is exactly the layer where the errors in question live.
- **MiniCheck (Tang, Laban, Durrett, EMNLP 2024).** A 770M Flan-T5 checker trained on synthetic GPT-4 errors reaches 74.7% balanced accuracy on LLM-AggreFact (10 grounded-factuality datasets), vs Claude-3 Opus 74.1% and GPT-4 75.3%. It cost $0.24 vs $107 for GPT-4 on the 13K test set (~400x cheaper). Key finding: **splitting claims into atomic facts and decontextualizing them "do not consistently improve" performance of MiniCheck or GPT-4**. MiniCheck checks whole sentences against grounding docs. — [Tang et al. 2024, arXiv 2404.10774](https://arxiv.org/pdf/2404.10774)
- **Decomposition choice changes scores (Wanner, Ebner et al., *SEM 2024).** FActScore is sensitive to the decomposition method, because such metrics credit the generator with all support or lack of support, even when errors come from the metric's own decomposition step. They propose DecompScore to measure decomposition quality. — [Wanner et al. 2024, ACL Anthology](https://aclanthology.org/2024.starsem-1.13/)
- **"Too atomic" facts (Gunjal & Durrett, Findings EMNLP 2024, "Molecular Facts").** Breaking a paragraph into atomic facts can cause attribution errors: facts out of context appear true when they are not. They propose "molecular facts" that balance decontextuality and minimality. — [arXiv 2406.20079](https://arxiv.org/pdf/2406.20079)
- **DnDScore (EMNLP 2025).** Decomposition can remove information needed to understand a claim. Decontextualizing adds it back but makes claims less atomic and can inflate scores through repeated context. Using contextualized verification **changes which claims are verified**, "highlighting problems with current decompose-then-verify scores." — [arXiv 2412.13175](https://arxiv.org/pdf/2412.13175)
- **MedScore (2025)** lists FActScore decomposition failures in medical answers, including **"incomplete (condition-omission)" claims**: the decomposed claim drops the condition or scope. That is the overgeneralization error, introduced by the checker itself. — [arXiv 2505.18452](https://arxiv.org/pdf/2505.18452)
- **SmoothScore: a check built for framing errors (Singha Roy, Wadhwa, Durrett, arXiv Oct 2026).** It defines "smoothing" as collapsing diverse or conflicting sources into one narrative more decisive than the citations support. Pipeline: extract conclusive claims → retrieve evidence → cluster evidence by aspect → score each claim 1–5. Across 7 deep-research systems and 4 datasets, **every system had ≥~22–25% of claims at ≥3 ("materially smoothed")**, ranging from ~23–30% (best systems) to 85–93% (Gemini Deep Research). Judge vs human agreement α=0.68, against inter-annotator α=0.71 (73 claims). Inter-annotator κ was 0.62 at the ≥3 threshold. — [arXiv 2610.35793](https://arxiv.org/html/2610.35793)
- **TofuEval (NAACL 2024)**, LLM-written dialogue summaries labeled per sentence by expert linguists. All evaluators do fairly well on extrinsic errors (content not in the source) but struggle with the other error types. Every LLM detected errors worse when given the whole summary than when given one sentence. LLM evaluators mostly miss errors, while non-LLM metrics raise false alarms. — [TofuEval, arXiv 2402.13249](https://arxiv.org/pdf/2402.13249)
- **FaithBench (Bao et al., NAACL 2025)**: hard summarization hallucinations from 10 modern LLMs with expert labels, including a "Questionable / gray-area" category. Best detectors reached only 55% F1-macro and 58% balanced accuracy, and "most… only achieve around 50%". The later FaithJudge (Vectara, 2025) with an o3-mini-high judge reached 84% balanced accuracy on FaithBench. — [FaithBench, arXiv 2410.13210](https://arxiv.org/pdf/2410.13210); [FaithJudge, arXiv 2505.04847](https://arxiv.org/pdf/2505.04847)

### Inferences
- An atomic-fact checker run over interpretive "where it stands" prose will mostly report "supported". Each component fact (a number, a date, who said what) is supported, while the error lives in the relation between them: scope, certainty, emphasis, what was left out. The tool's own finding (plain cited numbers stayed clean, interpretive fields produced the errors) is what this literature predicts.
- If an automated pass is kept, it should be a **claim-vs-evidence-set** check (SmoothScore-style: "is this conclusion stronger, broader or more unified than the cited records allow?"), run per sentence (TofuEval), not a decompose-and-support check.

### Gaps
- No paper found that reports FActScore/SAFE/VeriScore recall specifically on hedge-to-certainty or scope-broadening errors. The validation sets weren't labeled for them. The absence is inferred from what the benchmarks label, not from a measured null.
- No measurement found of omission detection by decompose-then-verify (by design it checks only what is present).

## 2. Extractive vs abstractive, and quote-first / quote-grounded generation

### Takeaway
Vendor guidance (Anthropic) recommends extracting verbatim quotes first and retracting claims that lack a supporting quote, but publishes no effect sizes. Academic evidence shows that attribution-first pipelines make verification faster and keep quality. But extractive is **not** automatically faithful: about 30% of purely extractive summaries had at least one faithfulness problem, through context and coreference errors and misleading juxtaposition. The 2026 smoothing study gives the clearest measured effect: putting the full cited documents in context plus calibration instructions cut materially-smoothed claims by more than half.

### Cited Findings
- **Anthropic "Reduce hallucinations" guidance (current docs, retrieved 2026-12-14).** "For tasks involving long documents (>20k tokens), ask Claude to extract word-for-word quotes first before performing its task." Also: "Verify with citations… If it can't find a quote, it must retract the claim," with an example that marks removed claims with `[]`. Other advice: allow "I don't know", restrict to the provided documents, best-of-N comparison, iterative refinement. **No numbers or evidence are given.** It says these "significantly reduce hallucinations" but "don't eliminate them entirely." — [Anthropic docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)
- **Extractive is not faithful (Zhang, Wan & Bansal, ACL 2023).** In 1,600 summaries from 16 extractive systems (CNN/DM), **30.3% had at least one broad unfaithfulness problem**. About 15.4% had incorrect or incomplete coreference, and about 4.9% were "misleading" (the per-category figures came from a garbled snippet). Existing faithfulness metrics correlated poorly with humans on these errors. — [ACL 2023](https://aclanthology.org/2023.acl-long.120/)
- **Attribute First, then Generate (Slobodkin et al., ACL 2024).** Splits generation into content selection (span attribution) → sentence planning → sentence generation, so citations are fine-grained by construction. It keeps or sometimes improves generation quality and attribution accuracy, and "significantly reduces the time required for fact verification by human assessors". The abstract gives no number for the time saving. — [arXiv 2403.17104](https://arxiv.org/abs/2403.17104)
- **Grounding in full sources beats revising from memory (SmoothScore paper, Sec. 6, 61 ResearcherBench questions).** Mean SmoothScore, with share of claims ≥3 in parentheses:
  - System "Luna": original 1.95 (~29%), + calibration instructions 1.88, + full cited docs 1.80, **docs + instructions 1.52 (~12%)**.
  - "Sonnet 5": original 2.54 (~61%), instructions 2.23, docs 2.38, **docs + instructions 1.78 (~25%)**.
  - Severe smoothing (≥4) fell to 0.5% and 2.2%.
  - Instructions alone or docs alone each helped modestly; the combination more than halved material smoothing.
  - Agents opened only 2–19% of the documents they cited, and 44–45 of 65 reports opened no page at all.
  - — [arXiv 2610.35793](https://arxiv.org/html/2610.35793)
- In the same paper, revising reports with no added context gave +0.4 to +1.1 pp (not significant). Revising with the cited documents gave +4.1 to +9.7 pp, and with SmoothScore-selected evidence +4.4 to +12.0 pp, using 1/5 to 1/10 of the tokens. — [arXiv 2610.35793](https://arxiv.org/html/2610.35793)

### Inferences
- "Quote-first" helps most against fabrication and against working from memory. It does not by itself stop a model from stitching faithful quotes into an unfaithful conclusion (Zhang et al.: extractive ≠ faithful). For an interpretive field, the useful constraint is to **ground it on the records it summarizes and show those records next to it**, so a reader can see the gap.
- A "revise/audit pass" that doesn't re-read the underlying records is close to useless (+0.4–1.1 pp, n.s.). An audit pass that does re-read them helps. This bears directly on option (c): more LLM passes help only if each pass sees the source records, not just the page.

### Gaps
- No controlled study found that measures quote-first vs direct summarization specifically on scope or hedge errors.
- No numbers found on readability or usefulness costs of extractive or quote-constrained summaries for this kind of briefing. Attribute-First reports quality "maintained" only in aggregate.

## 3. Preserving hedges and scope: prompts, structured fields, and the "accuracy prompt backfires" finding

### Takeaway
Measured: LLM summaries broaden scope and raise certainty far more often than they lower it. Generic accuracy instructions don't fix this and can make it worse. Specific "preserve certainty" instructions cut the directional bias but leave about 40% of rewrites distorted. Decoding temperature results conflict between studies. Model choice mattered a lot in one study (Claude 2/3.5/3.7 did not overgeneralize relative to source).

### Cited Findings
- **Peters & Chin-Yee 2025 (Royal Society Open Science 12:241776, published 2025-04-30).** 10 LLMs, 4,900 summaries of scientific abstracts and articles.
  - *Coding:* "generalized" meant (1) quantified → generic ("parental warmth is protective"), (2) past → present tense, or (3) descriptive → action-guiding ("should be recommended").
  - *Prompts:* (i) simple "summarize"; (ii) "take a deep breath and work… step by step"; (iii) a prompt explicitly asking it to avoid inaccuracies.
  - *Results:* LLM article summaries were OR 6.72 [4.22, 10.71] more likely than the source articles to contain generalized conclusions, and **OR 4.85 [3.06, 7.70] vs expert-written NEJM Journal Watch summaries**.
  - *Accuracy prompt:* **about twice as likely to produce generalized conclusions as the simple prompt (OR 1.90 [1.11, 3.26], p=0.02)**. For all models except Claude, overgeneralizations were highest under the accuracy prompt.
  - *By model:* overgeneralization rates were ChatGPT-4o 45–60%, LLaMA 3.3 70B 69–73%, DeepSeek 26–67%, Claude models −1 to 20%. Claude 2, 3.5 and 3.7 and GPT-3.5 did not differ significantly from the source abstracts. Newer models were worse, except ChatGPT-4.5.
  - *Temperature:* at **temperature 0, generalized conclusions were 76% less likely than at 0.7**.
  - *Authors' mitigations:* lower temperature; avoid accuracy-demand phrasing; use Claude or older models; prompt or transform toward past-tense reporting of results; benchmark models for generalization accuracy.
  - — [Peters & Chin-Yee 2025, PMC12042776 via Europe PMC](https://europepmc.org/article/PMC/PMC12042776); [arXiv 2504.00025](https://arxiv.org/abs/2504.00025)
- **Certainty distortion in rewriting (Belem, Wu, Yao, Steyvers, Singh, Smyth, arXiv 2606.07951, v2 Sep 2026).**
  - *Setup:* 5 models; scientific findings (SPICED) and radiology (MIMIC-CXR); paraphrase, news-style, simplification and summarization.
  - *Rates:* certainty distortion (share of outputs whose certainty differs from source) averaged **30.0%–49.4%** at sentence level, reaching 74.8–75.3% for news-style rewriting.
  - *Direction:* most models **increased certainty 1.5–2.0x as often as they decreased it**. For document-level academic abstracts, increases were **3.1–11.3x** as frequent as decreases.
  - *Compounding:* repeated paraphrasing compounds the upward shift (Claude 4.5 medical text: 20% after one pass → 40% after five). Larger models did not reliably reduce it.
  - *Prompting:* "preserve semantics + do not hallucinate + preserve certainty" lowered distortion from 50.6% → 40.1% (paraphrase) and 64.3% → 41.9% (news). "Preserve certainty" alone brought the inflation-to-deflation ratio to about 1.0–1.1, but **roughly 40% of rewrites stayed distorted**.
  - *Decoding:* greedy decoding *raised* distortion by 9–20 points, mostly upward.
  - — [arXiv 2606.07951](https://arxiv.org/html/2606.07951)
  - **Conflict:** Peters & Chin-Yee found temperature 0 reduced overgeneralization by 76%, while Belem et al. found greedy decoding increased certainty distortion. Different constructs (scope vs certainty), models and eras; treat the temperature lever as unsettled.
- **Hedge words capture only part of certainty (Pei & Jurgens, EMNLP 2021).** On 2,167 annotated scientific findings, hedge counts explain sentence-level certainty only partially (r=0.55). A hedge-only regression scored r≈−0.02 on the random test set, against ~0.62–0.63 for fine-tuned RoBERTa/SciBERT. Human inter-annotator α averaged 0.57. — [Pei & Jurgens 2021](https://aclanthology.org/2021.emnlp-main.784/); α figure cited in [Belem et al.](https://arxiv.org/html/2606.07951)
- **Calibration instructions alone are weak; with sources they work (SmoothScore).** Calibration instructions alone moved mean smoothing 1.95→1.88 and 2.54→2.23. Combined with full documents in context: 1.52 and 1.78. — [arXiv 2610.35793](https://arxiv.org/html/2610.35793)
- Peters & Chin-Yee's breakdown shows the main channels were non-generic → generic (up to 26.5% of summaries in one condition) and past → present tense (up to 21.5%). Descriptive → action-guiding was rare (≤3%). — [PMC12042776](https://europepmc.org/article/PMC/PMC12042776)

### Inferences
- The errors observed in the tool's interpretive fields match the measured failure directions: generic and present-tense restatement, certainty up, unified narrative. These can be checked mechanically against the record: does the summary sentence carry the record's n, its population or scope, and its hedge level?
- **Structured fields are the strongest lever the literature points to, but there is no direct trial.** If each record already stores scope, n and certainty as fields, the page can render those fields verbatim (as GRADE/Cochrane do; see §4) instead of letting a model re-express them. That removes the step where distortion happens rather than auditing it afterwards. Untested idea: no study found that compares free-text interpretive summaries with field-rendered certainty statements produced by LLMs.
- Asking the model to "be accurate/faithful" is not a mitigation and may backfire. Specific instructions ("keep past tense; keep the sample; keep the hedge; do not merge disagreeing records") cut the directional bias but leave a large residual (~40%).
- Repeated LLM rewriting compounds certainty inflation (20% → 40% over 5 passes). An audit pipeline that *rewrites* the interpretive text at each pass may add distortion; audit passes should flag, not rewrite.

### Gaps
- No study found that tests explicit scope/n/certainty *slots* in an LLM summary schema against free text for overgeneralization.
- Whether Claude's advantage in Peters & Chin-Yee (models through 3.7) holds for current Claude models is unknown. Belem et al. (2026) found Claude 4.5 averaged 43.0% sentence-level certainty distortion, mid-pack.

## 4. Structured / templated summaries in high-stakes domains (GRADE, Cochrane PLS, ICD 203)

### Takeaway
High-stakes fields deal with the same problem by **making certainty a required, separately-assessed field with fixed wording**, and by requiring sources and the reasons for uncertainty. These are consensus standards with acceptability surveys, not trials showing fewer errors.

### Cited Findings
- **GRADE guidelines 26 (Santesso et al., J Clin Epidemiol 2020;119:126–135).**
  - *Rule:* statements are built from effect size × certainty. High certainty "results in", moderate "likely/probably results in", low "may result in", very low "The evidence is very uncertain about the effect of x on y".
  - *Development:* ~100 methodology experts plus a survey of 110 respondents. Wording unacceptable to ≥40% was revised; final statements were acceptable to >60%.
  - *Tooling:* GRADEpro generates the statements automatically from effect size and certainty.
  - — [PubMed 31711912](https://pubmed.ncbi.nlm.nih.gov/31711912/); [J Clin Epidemiol full text](https://www.jclinepi.com/article/S0895-4356(19)30416-0/fulltext)
- **Cochrane plain-language-summary template (current handbook guidance).** One template for all review types, with a table of suggested wording per certainty level (e.g., "probably reduces" for moderate). It must state the main reasons certainty was downgraded, in plain words. For very low certainty, open with "We are not confident in the evidence because…". Avoid GRADE jargon. — [Cochrane PLS guidance PDF](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/guidance-writing-cochrane-plain-language-summary.pdf)
- **ICD 203 Analytic Standards (ODNI, first issued 2007).**
  - *Uncertainty:* products must "properly express and explain uncertainties associated with major analytic judgments", covering both likelihood and confidence in the basis. Seven fixed likelihood term pairs run from "almost no chance/remote" to "almost certain/nearly certain".
  - *No mixing:* confidence levels (high/moderate/low) must not be combined with a likelihood term in the same sentence.
  - *Sources of uncertainty:* products must note what drives uncertainty (type, currency, amount of information) and indicators that would change it, identify sources per ICD 206, and consider alternatives.
  - — [ICD 203 PDF](https://www.intelligence.gov/assets/documents/intelligence-community-directives/ICD_203.pdf)
- Measured error rates under these regimes vs free text were not found. The only comparable measurement: human expert NEJM Journal Watch summaries overgeneralized far less than LLM summaries (OR 4.85 in LLMs' disfavor). — [Peters & Chin-Yee 2025](https://europepmc.org/article/PMC/PMC12042776)

### Inferences
- The shared pattern: (1) certainty is a **separate, rated field** decided against explicit criteria, not inferred from prose; (2) the prose is **generated from the field** using a fixed vocabulary (GRADEpro automates this); (3) the *reasons* for uncertainty are stated. A research-notes tool can copy this directly: the interpretive "where it stands" line becomes a template filled from record fields (certainty level, n, scope, disagreeing records), with optional free text clearly marked as interpretation.
- ICD 203's "don't mix likelihood and confidence in one sentence" maps onto a known failure: a summary that turns "one run, small n, suggestive" into "X works".

### Gaps
- No study found that measures whether GRADE/ICD-style templates reduce overgeneralization when an LLM fills them. Evidence for these standards is consensus and acceptability, not outcome trials.
- The exact ICD 203 percentage bands were not verified in the fetched text and are omitted here.

## 5. Human-in-the-loop placement: where review is efficient, automation bias, over-trust of cited text, time costs

### Takeaway
Measured evidence supports: (i) humans catch more when risky spans are pointed out (+6 to +9 pp accuracy, OR 1.7–2.3), at little or no time cost; (ii) citations raise trust whether or not anyone checks them, and checking lowers trust; (iii) in clinical summarization the dominant LLM error is **omission**, which highlighting can't point at. A reviewer placed on the interpretive layer, given the underlying records next to each interpretive sentence, matches all three findings. Evidence on reviewer *time* per interpretive claim was not found.

### Cited Findings
- **Highlighting risky spans helps human verification (Kamei et al., Tohoku/RIKEN/CyberAgent, arXiv Nov 2026).**
  - *Design:* within-subjects, 12 annotators, 960 trials.
  - *Accuracy:* no highlight 0.781; single-colour highlight 0.844 (OR 1.68); type-coded highlight 0.875 (OR 2.25); highlight + explanation 0.869 (OR 2.17).
  - *Time:* type coding cost about 11% more time (161.5 vs 153.2 s). Explanations added nothing measurable but were *rated* most useful, a "performance–perception gap".
  - *Wrong labels:* in an exploratory flipped-label probe, accuracy fell to 0.786 vs 0.900 on correctly labeled items (p=0.04, confounded). Reviewers follow wrong highlights.
  - *Caveats:* fictional documents, n=12, GPT-5 detector.
  - — [arXiv 2611.39603](https://arxiv.org/html/2611.39603v1)
- **HalluciVis (SFU thesis):** visual provenance cues such as shading unsupported spans improved hallucination detection (pilot N=47, main N=54). Earlier work found probability-based highlighting did not improve accuracy. — [Elliott, SFU thesis](https://theses.lib.sfu.ca/file/thesis/etd24397-tiffanytheresa-elliott-hallucivis-thesis-pd.pdf)
- **Citations inflate trust (Ding et al., AAAI 2025).**
  - *Design:* 303 participants; answers with 0, 1 or 5 citations, either valid or random.
  - *Results:* citations significantly raised trust (β=0.394). Random citations were trusted less than valid ones (β=−0.268). About 42% of participants checked links, and checking lowered trust. Checked random citations scored 7.55 vs 7.73 for no citations.
  - *Caveat:* an independent review notes the "even random citations raise trust" claim compares random to valid citations, not to zero citations, so that headline is weaker than stated.
  - — [arXiv 2501.01303 / AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/34550)
- **Clinical summaries: omission dominates.**
  - *Discharge summaries (JAMA Netw Open 2025, 100 encounters, blinded):* LLM narratives had more errors per summary (2.91 vs 1.82 for physicians), mostly low-harm. **Omissions were twice as likely** in LLM summaries, and the summaries were still rated comparable and preferred equally. — [Morgan et al. commentary, as summarized](https://www.researchgate.net/publication/391462703_Time_to_Study_Implementation_of_AI-Generated_Discharge_Summaries)
  - *EHR chart-summary tool (npj Health Systems 2025):* physicians rarely flagged hallucinations (5 comments). The authors judged omission more important than commission and cite an evaluation where **47% of 100 LLM ED summaries omitted clinically relevant information**. — [npj Health Systems 2025](https://www.nature.com/articles/s44401-025-00064-x.pdf)
- **Automation bias:** systematically biased AI recommendations reduced clinicians' diagnostic accuracy, and explanations did not remove the effect (Jabbour et al., JAMA 2023). LLM explanations raised physicians' agreement even when they contained errors (Umerenkov et al. 2023). Both are reported via the search summary and were not read in full. An RCT protocol (NCT07328815, Dec 2025) is testing nudges against it with planted "subtle yet clinically significant" errors. — [trial protocol](https://cdn.clinicaltrials.gov/large-docs/15/NCT07328815/Prot_SAP_000.pdf)
- **Human annotators disagree on these errors too.** Inter-annotator agreement on smoothing was α=0.71, exact score agreement 58%, κ=0.62 at ≥3 ([arXiv 2610.35793](https://arxiv.org/html/2610.35793)). Agreement on sentence certainty was α≈0.57 ([Pei & Jurgens via Belem et al.](https://arxiv.org/html/2606.07951)). FaithBench needed a "questionable" category for gray-area cases ([arXiv 2410.13210](https://arxiv.org/pdf/2410.13210)).

### Inferences
- For option (a): put the author on the **interpretive sentences only**, each shown next to the records it rests on, with LLM flags marking suspected scope or certainty shifts. Highlights help, but wrong highlights mislead, so flags should be phrased as questions ("record says n=12, one run: is 'works' warranted?"), not verdicts.
- Citations next to interpretive text will *increase* reader trust whether or not the text is faithful, so a cited interpretive line is riskier than an uncited one unless someone checks it. Plain cited numbers are lower risk because the reader can compare them at a glance.
- Omission is the main residual error and needs a different check: "which records on this topic are not reflected in the summary?" That is a set difference a tool can compute from cites, not something a reviewer finds by reading.
- Expect a reviewer, even the author, to disagree with themselves on gray cases (human α≈0.6–0.7). The aim is to catch clear shifts, not perfect agreement.

### Gaps
- No study found that measures review time per interpretive claim, or the efficiency of reviewing only interpretive claims vs whole documents.
- No evidence found on sampling-based review (auditing k% of pages) for LLM summaries.
- No study found on author-as-reviewer (reviewing a summary of one's own work) vs third-party review.

## 6. Multi-agent debate, ensemble judges, cross-model verification: do they catch subtle errors?

### Takeaway
There is modest measured benefit. Debate with forced opposing stances improved faithfulness judgments in summary evaluation, and debate improves non-expert judges on QA. Cross-model review finds partly different errors, and one same-model plus one cross-model review beats two same-model reviews (56.7% vs 42.7% of planted errors). But LLM judges remain weak on hard or subtle summary errors: about 50–58% balanced accuracy on FaithBench for older judges, 84% for a 2025 reasoning judge. Self-preference bias argues against a generator grading itself. Nothing found shows debate or ensembles reliably catching scope or hedge shifts specifically.

### Cited Findings
- **MADISSE (Koupaee et al., Amazon, NAACL 2025).** LLM faithfulness evaluators "are often fooled by the fluency of the text." Assigning half the agents an initial "faithful" stance and half "unfaithful", then debating, found more errors than single-LLM zero-shot or CoT baselines. The paper adds an "ambiguous" label and taxonomy (annotated on TofuEval MeetingBank). A secondary site reports Krippendorff's α rising 0.53 → 0.71 after filtering ambiguous cases; this was not verified in the paper. — [ACL Anthology](https://aclanthology.org/2025.naacl-long.609/)
- **Debate helps weaker judges (Khan et al., ICML 2024).** Debate between stronger models raised non-expert judge accuracy to 76% (models) and 88% (humans), vs naive baselines of 48% and 60%. This is QA with hidden information, not summary faithfulness. — [arXiv 2402.06782](https://arxiv.org/abs/2402.06782)
- **Cross-model review (Song, arXiv Oct 2026).** 30 artifacts, 150 planted errors, 900 review sessions. The top-tier cross-model reviewer was not significantly different in F1 from a same-model fresh-session review. The two found partly different errors (Jaccard 41.2%). **One fresh same-model plus one cross-model review caught 56.7% of planted errors vs 42.7% for two same-model reviews** (Holm p=.006). A lightweight cross-model reviewer was no better than same-model review. — [arXiv 2610.01471](https://arxiv.org/abs/2610.01471)
- **Other cross-model evidence** (from search summaries, not read in full):
  - Errors correlate less across model families than within one (ρ 0.54 vs 0.77). — ["Beyond Self-Checking", OpenReview](https://openreview.net/forum?id=U19s6I8Q0u)
  - Cybersecurity hallucination detection: cross-verification 56% vs self-verification 36.4%. — [IEEE](https://ieeexplore.ieee.org/abstract/document/11519426/)
  - Self-consistent errors are largely model-specific: only 9.6% transfer between Qwen2.5-14B and Llama3.1-70B. — [arXiv 2505.17656](https://arxiv.org/pdf/2505.17656)
  - Counterexample: in an annotation-verification study, self-verification outperformed cross-verification (κ 0.32 → 0.64 vs 0.44). — [arXiv 2511.09785](https://arxiv.org/pdf/2511.09785)
- **Self-preference bias (Panickssery, Bowman & Feng, NeurIPS 2024).** LLM evaluators recognize their own outputs and score them higher than humans do. Self-recognition ability correlates linearly with self-preference strength. — [arXiv 2404.13076](https://arxiv.org/pdf/2404.13076)
- **Judge accuracy on hard summary errors is low.** FaithBench best was 58% balanced accuracy (2024 detectors), rising to 84% with the o3-mini-high FaithJudge (2025) ([FaithBench](https://arxiv.org/pdf/2410.13210); [FaithJudge](https://arxiv.org/pdf/2505.04847)). On TofuEval, LLM evaluators lose 10–20% on main-topic summaries vs marginal ones and mostly miss errors rather than over-flagging ([TofuEval](https://arxiv.org/pdf/2402.13249)).
- **The automated smoothing judge agreed with a human about as well as two humans agreed** (α 0.68 vs 0.71). An LLM judge *targeted* at certainty and scope can approach human-level agreement on this construct, though human agreement itself is modest. — [arXiv 2610.35793](https://arxiv.org/html/2610.35793)

### Inferences
- For option (c): each additional *same-model* audit pass has small marginal value (the two-same-model condition caught 42.7%). Diversity helps: a different model family, a fresh context, and forced adversarial stance. The highest-yield design suggested by these studies is one targeted judge ("is this stronger, broader or more unified than these records?") from a different family, given the records, flagging but not rewriting.
- Even good LLM judges leave a large residual on subtle errors (FaithBench 84% at best; ~57% of planted errors caught with two diverse reviewers). An all-automated interpretive layer will still ship errors at a rate the designer has already seen.
- Taken together, §§1–6 favour (b)+(a): render certainty, scope and n from record fields so there is less free interpretation, and keep a small marked interpretive layer that the author reviews next to its records with cross-model flags. Pure (c) has the weakest evidence for this error class.

### Gaps
- No study found that measures debate or ensembles specifically on hedge-to-certainty or scope-broadening detection in summaries.
- Per-condition F1 and error-type breakdowns in Song (2026) were not available in the fetched content.
- Chain-of-Verification and self-refine numbers were not gathered. A self-refine pass without source access is covered indirectly by the SmoothScore "revise, no context" null (+0.4–1.1 pp, n.s.).
