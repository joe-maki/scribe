# Subtle unfaithfulness in LLM summaries and syntheses: taxonomies, prevalence, agreement

Scope: errors that keep numbers and citations correct but change meaning or framing. These are overgeneralized scope, hedges hardened into certainty, dropped caveats and omissions, misattribution (the summarizer's reading credited to the source), and mixing superseded with current figures. Research was done 2026-12-14. Paper dates are given inline. Unless marked otherwise, numbers come from primary papers or reports read in this session. Items labelled "aggregator" or "from memory, unverified" are flagged where they appear.

Quick map from the observed audit errors to the closest research category. The map itself is my synthesis; the sources are under each question below.

| Observed error | Closest named categories in the literature |
|---|---|
| Scope overgeneralized ("on one chapter" / "in this sample" dropped) | Peters & Chin-Yee "generics" (quantified to unquantified) and "present tense" generalization; TofuEval "Reasoning Error (faulty extrapolation)"; FRANK "Circumstance Error" (my mapping); FABLES example "overgeneralized narrative style" |
| Hedge turned into certainty ("partly yes" became "turned out to be") | TofuEval "Tense/Aspect/Modality Error" and "Stating Opinion-as-Fact"; Du et al. 2026 "Certainty Assertion"; Baradziej 2026 "hardening"; Kolagar & Zarcone 2024 "uncertainty transfer"; Sumner 2014 / spin literature (correlational to causal) |
| Dropped caveats / omissions | FABLES omission taxonomy (summary-level); Ramprasad 2024 "missed detail" logical error; clinical omission literature (MED-OMIT, OmitEHR); EBU/BBC "context" criterion. There is **no** omission category in FRANK, AggreFact or SummEdits. |
| Summarizer's interpretation credited to the source | Ramprasad 2024 "Circumstantial/Contextual Inference" and "misattribution"; TofuEval "Misreferencing"; FABLES "Indirect"/"Subjective" reasoning types; EBU/BBC "editorialization", "opinion vs fact" and "sourcing" |
| Pre-correction and post-correction figures mixed | DRAGged/CONFLICTS "Outdated Information" conflict type; ConflictBank "temporal" conflicts; EBU/BBC "outdated information". No summarization benchmark found that targets this directly. |

---

## Q1. Which faithfulness / factual-consistency taxonomies exist, which categories match these errors, and what prevalence do they report for modern LLMs?

### Takeaway
The early taxonomies (FRANK 2021, AggreFact 2023, SummEdits 2023) target entity, predicate and added-content errors of fine-tuned models. They have no category for omission, and none for scope or hedge drift. The LLM-era taxonomies add exactly the categories in question: TofuEval (2024) has "Stating Opinion-as-Fact", "Tense/Aspect/Modality", "Reasoning (faulty extrapolation)", "Misreferencing" and "Nuanced Meaning Shift"; Ramprasad et al. (2024) has "Circumstantial Inference" and "misattribution"; FABLES (2024) has "PartialSupport" claims plus a summary-level omission taxonomy. Modern LLMs make few outright false claims. FABLES finds 2–11 % of claims unfaithful, but a further 7–17 % only partially supported. At the summary level, 15–50 % of summaries contain at least one error, depending on model and domain. That range overlaps the 20–50 % item-level rate seen in the audits.

### Cited Findings
**FRANK (Pagnoni, Balachandran & Tsvetkov, NAACL 2021). Foundational taxonomy, pre-LLM summarizers.**
- The typology is based on frame semantics and has three groups. Semantic frame errors are Predicate (PredE), Entity (EntE) and Circumstance (CircE). Discourse errors are Coreference (CorefE) and Discourse link/connector (LinkE). Content verifiability errors are Out-of-article (OutE) and Grammatical (GramE). There is also "Other" (OthE). The dataset has 2,250 annotated summaries from CNN/DM and XSum. — [FRANK, ACL Anthology](https://aclanthology.org/2021.naacl-main.383/); [arXiv 2104.13346](https://arxiv.org/abs/2104.13346)
- Prevalence (fine-tuned models, 2021): 92 % of XSum summaries and 43 % of CNN/DM summaries contain at least one factual error. Even BERTSum and BART have 23 % and 27 % on CNN/DM. The most frequent classes are EntE and CorefE (CNN/DM) and OutE and EntE (XSum). "Other" is about 1 % of errors. — [FRANK](https://arxiv.org/abs/2104.13346)
- FRANK has no omission category: OutE is about *added* content. Hedge or modality shift has no named category either. — [FRANK](https://arxiv.org/abs/2104.13346) (category list); the conclusion about what is absent is mine, from the list.

**AggreFact (Tang et al., ACL 2023)**
- AggreFact merges nine earlier benchmarks and maps them onto one typology: intrinsic or extrinsic × noun phrase / predicate / entire sentence. It stratifies by summarizer era (OLD, EXFORMER, FTSOTA). Its key point is that detector gains reported on OLD-model errors overstate performance on modern summaries. On CNN/DM, about 50 % of errors are extrinsic. — [AggreFact, ACL Anthology](https://aclanthology.org/2023.acl-long.650/); [arXiv 2205.12854](https://arxiv.org/abs/2205.12854)

**SummEdits (Laban et al., EMNLP 2023)**
- It has 10 domains and 6,348 samples. Inconsistencies are synthetic LLM-made edits, typed as Entity Modification, Antonym, Hallucination or Negation. Inter-annotator agreement (IAA) is about 0.9 Cohen's κ. — [SummEdits, ACL Anthology](https://aclanthology.org/2023.emnlp-main.600/)
- From memory, unverified this session: GPT-4 was about 8 points below estimated human performance, and most LLMs were near chance. Check this in the paper's main table before citing.

**DiverSumm (Zhang, Xu & Perez-Beltrachini, EACL 2024)**
- It is a faithfulness benchmark covering long documents, meetings and multi-document summarization, introduced with the InFusE NLI-based metric. I did not get per-error-type prevalence numbers from the abstract. — [arXiv 2402.17630](https://arxiv.org/abs/2402.17630)
- Not to be confused with **DiverseSumm** (Huang et al., NAACL 2024), a multi-document news benchmark about conflicting and diverse information. LLM summaries there were "faithful" but had poor coverage. See Q5. — [ACL Anthology 2024.naacl-long.32](https://aclanthology.org/2024.naacl-long.32/)

**TofuEval (Tang et al., NAACL 2024). The closest match to "framing" errors.**
- Its error types are defined in Appendix G.1 of the paper:
  - **Stating Opinion-as-Fact:** presents as fact a proposition the source attributes to someone's opinion, without uncertainty markers.
  - **Tense/Aspect/Modality:** the modality differs from the source.
  - **Reasoning Error:** a wrong inference, including "faulty extrapolation", from grounded premises.
  - **Misreferencing:** a property grounded in one entity is attributed to another.
  - **Nuanced Meaning Shift:** a paraphrase changes the meaning.
  - **Extrinsic Information** and **Contradiction** complete the list.

  — [TofuEval arXiv HTML](https://arxiv.org/html/2402.13249v1); [ACL Anthology](https://aclanthology.org/2024.naacl-long.251/)
- Prevalence covers 1.5K topic-focused summaries of MediaSum and MeetingBank, annotated by professional linguists. For GPT-3.5-Turbo, the sentence-level error rate is 8.8 % on main topics and 13.6 % on marginal topics (MediaSum), and 4.4 % / 9.4 % (MeetingBank). Its summary-level rates are 22.2 % / 27.2 % (MediaSum) and 10.9 % / 19.8 % (MeetingBank). Averaged across five summarizers (Vicuna-7B, WizardLM-7B/13B/30B, GPT-3.5), summary-level error is 37.2 % / 46.0 % (MediaSum) and 30.4 % / 43.6 % (MeetingBank). Summaries on marginal topics are consistently worse. — [TofuEval](https://arxiv.org/html/2402.13249v1)
- The paper reports that LLM evaluators, including GPT-4, detect non-extrinsic error types (reasoning, opinion-as-fact, modality) much worse than specialised non-LLM factuality metrics do. GPT-3.5 catches about 50 % of extrinsic errors, roughly 30 points below non-LLM metrics. — [TofuEval](https://arxiv.org/html/2402.13249v1)

**Ramprasad, Ferracane & Lipton (ACL 2024), on GPT-4 and Alpaca-13B dialogue summaries (SAMSum, DialogSum)**
- About 23 % of GPT-4 summaries contain inconsistencies, and over 30 % of LLM summaries overall do. The paper contrasts this with under 5 % for GPT-3 on news (Zhang et al. 2023). — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487); [ACL Anthology](https://aclanthology.org/2024.acl-long.677/)
- It introduces the new category **Circumstantial Inference** (called "Contextual Inference" in the ACL version): supplemental information inferred from circumstantial evidence but not stated in the source. This is **about 38 % of LLM errors versus 1 % of BART errors**. Logical errors fall to 17 % of LLM errors, against over 50 % for fine-tuned models. The authors argue that some such inferences may be reasonable. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)
- The paper's "logical error" class includes "missed detail", where a summary would be correct except for an omission. That makes it one of the few taxonomies that counts an omission as an inconsistency. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)

**FABLES (Kim et al., COLM 2024): book-length summaries, 3,158 claim annotations, 26 books**
- Claim labels by model (% Faithful / Unfaithful / PartialSupport / Can't verify) — [FABLES arXiv 2404.01261](https://arxiv.org/abs/2404.01261):

  | Model | Faithful | Unfaithful | PartialSupport | Can't verify |
  |---|---|---|---|---|
  | Claude-3-Opus | 90.89 | 2.10 | 6.65 | 0.35 |
  | GPT-4 | 78.15 | 4.55 | 15.98 | 1.32 |
  | GPT-4-Turbo | 77.62 | 7.64 | 12.08 | 2.66 |
  | GPT-3.5-Turbo | 71.52 | 11.26 | 13.08 | 4.14 |
  | Mixtral | 68.67 | 11.47 | 17.20 | 2.66 |

- Unfaithful claims by type (n = 205, multi-label): character or relationship *state* 38.6 %, event 31.5 %, cause/effect 11.2 %, high-level 11.2 %, introspection 7.5 %. By the reasoning needed to verify them: **Indirect 50.2 %**, Direct 36.8 %, Subjective 7.2 %, Extra info 5.7 %. Most unfaithful claims therefore need inference over the text to catch, not a string lookup. — [FABLES](https://arxiv.org/abs/2404.01261)
- Annotated examples include "overgeneralized narrative style" (a book called non-linear with shifting viewpoints when it is "almost exclusively from Aurelia's point of view and is linear"), misattributed cause, unsupported characterization, and subjective interpretation. — [FABLES](https://arxiv.org/abs/2404.01261) (Appendix E/F)
- Summary-level "Vague/Generic" rates: Claude-3-Opus 0.0 %, GPT-4 3.9 %, GPT-4-Turbo 23.1 %, GPT-3.5 38.5 %, Mixtral 38.5 %. — [FABLES](https://arxiv.org/abs/2404.01261)

**Severity rather than binary labels (Ramprasad, Mani, Tan, Wallace & Ferracane, arXiv Dec 2026, NeurIPS 2026)**
- The paper annotates spans by implausibility and by impact. Summarizers were Falcon-7B, Gemini Pro, GPT-4, LLaMA-70B/7B and Mistral-7B, on XSum, Reddit and ACI-Bench clinical dialogues. 34.9 % of hallucinated spans were plausible and low-impact, and 29.2 % were highly implausible and high-impact. Among moderately implausible spans (29 %), 57 % were high-impact. GPT-4 hallucinates *more often* than Mistral-7B or LLaMA-7B, but more mildly, so binary scoring reverses the model ranking. — [arXiv 2612.11636](https://arxiv.org/abs/2612.11636)

**Other fine-grained hallucination taxonomies**
- From memory, unverified: FAVA (Mishra et al. 2024: entity, relation, contradictory, invented, subjective, unverifiable). Not checked this session.

### Inferences
- The observed error mix is the LLM-era pattern. These studies show modern models making few entity or number swaps (the FRANK-era bulk) and relatively more inference-level errors: circumstantial inference, indirect-reasoning claims, partial support, opinion-as-fact. Getting numbers and citations exactly right is consistent with these studies. It is not evidence of faithfulness.
- FABLES's "PartialSupport" column, 7–17 % of claims even for top models, is probably where most "misframed but not false" items would land. It is several times larger than the "Unfaithful" column. A binary faithful/unfaithful check would undercount the observed error class.
- Category mapping for the audit (my judgement, not from any paper):
  - "in this sample" → "people" is a CircE/scope error, or TofuEval faulty extrapolation.
  - "partly yes" → "turned out to be" is a TofuEval Tense/Aspect/Modality or Opinion-as-Fact error.
  - The summarizer's interpretation credited to the author is Circumstantial Inference plus misattribution.
- Item-level 20–50 % is in line with the summary-level rates in these studies: TofuEval average 30–46 %; GPT-4 about 23 % on dialogue; EBU 45 % (Q5). It is not anomalous for current models.

### Gaps
- The error-type distribution percentages for TofuEval (Figure 4) and FRANK (Figure 2) are only in figures. I could not extract numbers.
- I found no benchmark that labels "scope qualifier dropped" as its own category in general (non-science) summarization. It falls under extrapolation, circumstance or generalization depending on the taxonomy.
- DiverSumm per-error prevalence was not retrieved.
- No study found that measures these categories in summaries of *the summarizer's own working notes or research logs*, which is the use here. All the evidence is from news, dialogue, books, science and clinical text.

---

## Q2. Overgeneralization / generalization bias in LLM summaries of scientific research (Peters & Chin-Yee 2025 and follow-ups)

### Takeaway
Peters & Chin-Yee (Royal Society Open Science, 30 Apr 2025) is the key study. Across 4,900 summaries from 10 models, LLM summaries were about 2× as likely as the source abstracts to state generalized conclusions, and 4.85× as likely as expert-written NEJM Journal Watch summaries. Claude models (2, 3.5 Sonnet, 3.7 Sonnet) were the only family not significantly worse than the source. **Asking for accuracy made it worse (OR 1.90)**, newer models tended to be worse, and temperature 0 helped a lot. Follow-ups are few and mostly preprints or press reports. They point the same way: simplification and "practical implications" prompts increase causal or overgeneral claims, LLMs absorb spin, and some prompts reduce it.

### Cited Findings
- **Design.** There were 200 abstracts (100 medical, 100 multidisciplinary) and 100 full clinical articles with matching NEJM Journal Watch summaries. In total, 4,900 summaries (4,300 of abstracts, 600 of articles) from 10 models were produced under three prompts (simple, systematic, accuracy) at temperatures 0, 0.7 and UI default. — [Peters & Chin-Yee 2025, PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/); [RSOS DOI 10.1098/rsos.241776](https://royalsocietypublishing.org/doi/10.1098/rsos.241776)
- **How it was coded.** A text is "generalized" if it has any of three features:
  - generics: an unquantified claim about a whole category, replacing a quantified one;
  - present tense: past-tense findings restated in the present;
  - action-guiding: descriptive findings restated as recommendations.

  "Specific algorithmic overgeneralization" means a summary introduces a generalization that is absent from its source. The source is the baseline; whether the source's own generalizations were warranted is not judged. — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Coding reliability.** Cohen's κ ranged from 0.79 (95 % CI 0.70–0.87) to 0.95 (0.91–0.99). — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Baseline.** 54 % of original abstracts (108/200) already contained generalized conclusions, and 20 % of medical abstracts did. — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Overall.** LLM summaries were about 2× as likely as originals to generalize (B = 0.693, p < 0.001). Article summaries versus the articles had OR 6.72 (4.22–10.71). LLM versus NEJM JW summaries had **OR 4.85 (3.06–7.70)**. NEJM JW versus the articles was not significant (p = 0.309), so the expert humans did not overgeneralize. — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **By model** (overall algorithmic overgeneralization, OAO = excess share of summaries generalizing relative to originals) — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/):
  - LLaMA 3.3 70B: 69–73 % (worst; B = 3.672)
  - ChatGPT-4o: 45–60 %
  - DeepSeek: 26–67 %
  - GPT-4 Turbo: 12.5–21.5 % (30–36 % on medical)
  - LLaMA 2 70B: 13 %
  - ChatGPT-4.5: 21 % on medical
  - Not significantly different from source: GPT-3.5 Turbo (p = 0.058), Claude 2 (OAO −1 %), Claude 3.5 Sonnet (4–19 %), Claude 3.7 Sonnet (20 %, p = 0.064). Claude had "consistently the lowest" rates.
- **Prompting for accuracy backfired.** The accuracy prompt versus the simple prompt gave **OR 1.90 (1.11–3.26), p = 0.02**. GPT-3.5 Turbo OAO went from 7 % to 15.5 %, and GPT-4 Turbo from 16.5 % to 21.5 %. A "systematic / step-by-step" prompt had no effect (p = 0.587). — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Temperature.** Temperature 0 versus 0.7 gave B = −1.432, about 76 % lower odds of generalized conclusions. Retesting did not change results. — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Newer models tended to be worse.** The authors recommend lower temperature, past-tense and indirect reporting prompts, and benchmarking for "generalization accuracy". — [Phys.org coverage](https://phys.org/news/2025-05-prominent-chatbots-routinely-exaggerate-science.html); [RSOS](https://royalsocietypublishing.org/doi/10.1098/rsos.241776)
- **Spin (Yun et al., CHIL 2025).** Across 22 LLMs, models were "across the board more susceptible to spin than humans" when interpreting trial abstracts. Spin in the source abstract carried into more favourable plain-language summaries written by GPT-4o-mini, Claude 3.5 Sonnet and OpenBioLLM-70B. LLMs could *recognise* spin, and prompting could mitigate its effect. — [Yun et al. 2025, PMLR 287](https://proceedings.mlr.press/v287/yun25a.html); [arXiv 2502.07963](https://arxiv.org/abs/2502.07963)
- **Causal overstatement (Isch, Dörr et al., Penn Annenberg, reported Oct 2026).** This analysed about 200k social-science articles: 46 % use causal language, rising from about 20 % in 2000 to over 60 % in 2024. Five LLMs asked to explain at an eighth-grade level or to stress "practical implications" all became *more* likely to make causal claims. Certain other prompts gave *fewer* causal overstatements than the abstracts themselves. The press release does not give the magnitudes, the prompts or the model names. — [Penn ASC news](https://www.asc.upenn.edu/news-events/news/when-causality-overstated-ai-can-help-or-make-it-worse) (secondary; the primary paper is linked there but was not read)
- **Headlines from correlational abstracts (arXiv 2412.10509, Dec 2024).** Correlational versus causal headline shares varied by model and role. For example, Claude 3.5 Sonnet's correlational headlines dropped from 85.7 % to 71.7 % under a causal cue. — [arXiv 2412.10509](https://arxiv.org/abs/2412.10509)

### Inferences
- Peters & Chin-Yee's three markers (generic versus quantified, present versus past tense, descriptive versus action-guiding) are cheap to code, with κ ≥ 0.79. They map directly onto the observed "dropped 'on one chapter' / 'in this sample'" errors and could be used as an audit checklist.
- The accuracy-prompt result is relevant to any "be faithful" instruction in a summarizer prompt. Such an instruction may not help, and may hurt. The mechanism is not established; the authors speculate. Two hedge studies (Q3) found the opposite for an explicit, specific "preserve hedges" instruction. The working hypothesis is that generic "be accurate" instructions and specific named-construction instructions behave differently. This is a single-study contrast, not established.

### Gaps
- This is effectively one peer-reviewed study (Peters & Chin-Yee). I found no independent replication with newer frontier models (e.g., Claude 4.x, GPT-5.x). The "newer models are worse" trend rests on 10 models and is confounded by UI versus API access.
- The Penn causal-overstatement paper's numbers were not read at the primary source.
- No study found that measures overgeneralization in summaries of the summarizer's *own* research notes, or of non-science text, with this coding scheme.

---

## Q3. Hedge, uncertainty and certainty shifts in summaries (epistemic markers, certainty drift, press-release exaggeration and its LLM versions)

### Takeaway
Hedge loss is the default. Two 2026 studies independently found that LLM summaries keep source uncertainty less than half the time. Du et al.: about 40 % of hedged propositions become definite assertions, and baseline retention is 34–46 %. Baradziej: claim-level hardening is 0.59–0.85 across six open models, and explicit hedges are retained about 8 % of the time. A specific "preserve uncertainty" instruction helps but does not fix this, and can overcorrect into *softening*. The human baseline (Sumner et al. 2014) shows that exaggeration arises at the first rewrite step (the press release) and then propagates downstream at 58–86 %.

### Cited Findings
- **Du, Lu & Qu, "Possible or Definite?" (arXiv, 16 Jun 2026), on clinical handoff summarization and patient-friendly revision.** Models were gpt-oss-120b, gemini-2.5-flash and claude-haiku-4.5. — [arXiv 2606.18471](https://arxiv.org/abs/2606.18471)
  - Baseline Uncertainty Retained Rate in summarization was 43.3–45.6 %, and in revision 33.6–39.0 %.
  - The baseline Certainty Assertion Rate (hedge removed, made definite) was **37.9–41.9 %** (summarization) and 42.7–45.0 % (revision): "roughly two in five" retained propositions.
  - Partial shifts and over-hedging together were under 8 %. The failure is a *collapse* to certainty, not a small change in degree.
  - A "Guarded" prompt raised retention by 7–19 points, but the best was only 62.5 %. It lowered the Certainty Assertion Rate to 23.6–29.3 % in summarization.
  - Human agreement was 82 % accuracy, κ = 0.61 (two medically trained authors, 891 pairs).
- **Baradziej, "Do large language models keep the hedge?" (Frontiers in Language Sciences, 12 Oct 2026).** The corpus was 42 aviation and maritime incident reports (ASRS, MAIB), each containing at least one weakener. Six open-weight models were tested (deepseek-v4-flash, glm-5.1, gpt-oss:120b, kimi-k2.6, minimax-m3, qwen3.5), and there were 650 summaries. — [Frontiers 10.3389/flang.2026.1953328](https://www.frontiersin.org/journals/language-sciences/articles/10.3389/flang.2026.1953328/full)
  - Under a plain prompt, claim-level hardening (a source weakener missing from the summary) ranged from 0.59 (minimax-m3) to 0.85 (glm-5.1), 0.70 pooled. Explicit hedge retention was about 0.08 (range 0–0.15), and epistemic-modal retention about 0.34.
  - A "preserve uncertainty" instruction cut hardening to 0.24–0.40 (pooled 0.35; OR 0.12, 95 % CI 0.03–0.49). But **softening became the majority outcome**, with significant passage-level softening in three models. A paraphrased instruction had a smaller, non-significant effect (OR 0.59, p = 0.29).
  - Caveats stated by the author: one human annotator on 24 pairs; lexicon precision of 0.23 for epistemic modals; 38 clusters; 106 empty outputs; longer prompts confound the instruction effect.
- **Kolagar & Zarcone (UncertaiNLP @ EACL 2024)** proposed a method for evaluating the "fidelity of uncertainty transfer" in summarization, with an uncertainty taxonomy and LLM-based annotation. A later paper cites it for the hypothesis that LLMs inherit training-data bias "in which hedges are often removed for simplicity". — [ACL Anthology 2024.uncertainlp-1.5](https://aclanthology.org/2024.uncertainlp-1.5/); [Du et al. citing it](https://arxiv.org/abs/2606.18471)
- **TofuEval** treats modality shift ("Tense/Aspect/Modality") and opinion presented without uncertainty markers ("Stating Opinion-as-Fact") as named faithfulness errors. — [TofuEval](https://arxiv.org/html/2402.13249v1)
- **Peters & Chin-Yee's "present tense" marker** (past-tense finding → present-tense general truth) is another form of certainty drift. — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **Human baseline: Sumner et al., BMJ 2014 (462 press releases from 20 UK universities, 2011; 668 news stories).** Relative to the paper, press releases contained exaggerated advice 40 % of the time (95 % CI 33–46), exaggerated causal claims from correlational data 33 % (26–40), and human inference from animal studies 36 % (28–46). When the press release exaggerated, news stories repeated it 58 %, 81 % and 86 % of the time respectively, against 17 %, 18 % and 10 % when it did not. — [Sumner et al. 2014, PubMed](https://pubmed.ncbi.nlm.nih.gov/25498121); [PMC4262123](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4262123/)
- **Replication.** A Wellcome Open Research replication found highly similar causal-claim exaggeration levels and press-release→news association. It found no significant association for exaggerated advice. — [Wellcome Open Research 4:148](https://wellcomeopenresearch.org/articles/4-148/v2)
- **Spin propagation by LLMs:** see Yun et al. 2025 under Q2. — [PMLR 287](https://proceedings.mlr.press/v287/yun25a.html)

### Inferences
- "Partly yes" becoming "turned out to be" is the modal hedge failure in both 2026 studies. The literature says this is the *expected* behaviour, not an occasional slip. A rate of 40–70 % per hedged proposition dwarfs the item-level 20–50 % the audits saw, which suggests the audits may be *undercounting* hedge loss (my inference).
- Sumner's propagation figures (58–86 %) bear on downstream use. If a misframed summary becomes the input to later syntheses, the framing will likely persist. That is a human-media analogy; it has not been measured for LLM chains.
- On prompts: generic "be accurate" hurt in Peters, and specific "preserve hedges" helped in Du and Baradziej, but with overcorrection. Any fix should be measured in both directions, hardening *and* softening.

### Gaps
- Kolagar & Zarcone's numeric results were not retrieved.
- From memory, unverified: Pei & Jurgens (EMNLP 2021) found science *news* was not dramatically more certain than the papers. If correct, this would complicate the "press always hardens" narrative. Verify before citing.
- I found no study of hedge preservation in multi-document *synthesis* (as opposed to single-document summaries), or in summaries of informal research notes.

---

## Q4. Omission errors: what summaries leave out, and whether benchmarks count omission as unfaithfulness

### Takeaway
Omission is common and largely invisible to standard faithfulness benchmarks. FRANK, AggreFact, SummEdits and FABLES's claim-level labels check only whether *stated* content is supported. FABLES treats omission as a separate, summary-level label. Under that label, 52 % (Claude-3-Opus) to 85 % (GPT-3.5) of book summaries were flagged for omitting key information. In clinical summarization, omissions outnumber hallucinations, and in one study were rated nearly as harmful as inaccuracies. Few taxonomies treat omission as an inconsistency; one exception is Ramprasad 2024's "missed detail", where a summary is "correct except for an omission".

### Cited Findings
- **FABLES omission taxonomy** has five categories: characters, events, attributes/details, relations and themes. Summaries flagged for omissions: Claude-3-Opus 52.0 %, GPT-4 65.4 %, Mixtral 65.4 %, GPT-4-Turbo 80.8 %, GPT-3.5-Turbo 84.6 %. Event omissions were 33–65 % across models. Other summary-level issues: over-emphasis 19–46 %, under-emphasis 12.5–38.5 %, and a systematic over-emphasis on the end of the book. — [FABLES arXiv 2404.01261](https://arxiv.org/abs/2404.01261)
- In FABLES, omission is annotated separately from claim faithfulness (summary-level free-form comments, then categorised), so it does not enter the faithfulness percentages. — [FABLES](https://arxiv.org/abs/2404.01261)
- **Ramprasad et al. 2024** count "missed detail" (correct except for an omitted fact) as a logical-error subtype of inconsistency. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)
- **Clinical, UCSF ED summaries (PLOS Digital Health 2025, 100 encounters).** GPT-4 summaries had inaccuracies in 10 %, hallucinations in 42 % and **omissions in 47 %**. Mean potential-harm score: inaccuracies 0.70, omissions 0.67, hallucinations 0.42 (on a 0–7 scale; overall mean 0.57). — [PMC12173386](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12173386/)
- **npj Digital Medicine framework** measured a 1.47 % hallucination rate and a 3.45 % omission rate (sentence/fact level). It cites Moramarco et al.: 3.9 errors and 6.6 omissions per BART note, against 1 error and 4 omissions per human note. — [npj Digit. Med. 2025](https://www.nature.com/articles/s41746-025-01670-7)
- **MED-OMIT (Curai, arXiv Nov 2023)** splits the source into facts and scores each omission's importance by its effect on a simulated differential diagnosis. Its premise is that omissions "can produce a misleading picture". — [arXiv 2311.08303](https://arxiv.org/abs/2311.08303)
- **OmitEHR (arXiv Nov 2026)** found a mean of 5.64 clinician-confirmed omissions per summary in a blinded review of 25 admissions. It cites a study of 147 AI chart summaries in which clinicians flagged 46 omissions and only 5 hallucinations. — [arXiv 2611.19343](https://arxiv.org/abs/2611.19343)
- **Unstandardised measurement.** Reported omission rates range from about 3 % to 47 % depending on the unit (fact versus summary) and the relevance criterion. A non-peer-reviewed GitHub meta-analysis pools LLM clinical-summary omissions at 20.7 % (95 % CI 11.5–34.6; 7 studies). Treat it as weak. — [GitHub meta-analysis (not peer-reviewed)](https://github.com/rtmalikian/llm-clinical-summarization-errors-meta-analysis)
- **EBU/BBC 2025.** "Providing sufficient context" was the third-largest source of significant issues: 14 % of responses, up to 23–24 % for Copilot in some cuts. — [EBU/BBC News Integrity in AI Assistants, Oct 2025](https://www.ebu.ch/files/live/sites/ebu/files/Publications/MIS/open/EBU-MIS-BBC_News_Integrity_in_AI_Assistants_Report_2025.pdf)
- **Coverage in multi-document settings.** DiverseSumm found LLM summaries "can generate faithful summaries" but "often lack adequate coverage" of diverse or conflicting information. — [Huang et al., NAACL 2024](https://aclanthology.org/2024.naacl-long.32/)

### Inferences
- A dropped caveat is a hybrid error. The remaining claim is "supported" by the source (so it passes claim-level faithfulness), but the reader is left with an unsupported overall impression. Standard pipelines (claim extraction → NLI or LLM verification) are structurally blind to it. Catching it needs a source-side pass: enumerate the source's caveats, limitations and scope qualifiers, then check that each survives. MED-OMIT and OmitEHR do this for clinical facts.
- Caveat or limitation omission specifically (as opposed to plot or clinical-fact omission) is unmeasured in the sources I found. The closest proxies are Peters's "generics" and the EBU "context" criterion.

### Gaps
- I found no benchmark that measures omission of *limitations and caveats* in research-paper summaries specifically.
- I found no evidence on whether minority or dissenting findings are disproportionately dropped in multi-document synthesis, beyond DiverseSumm's general coverage finding.

---

## Q5. Misattribution and source conflation in multi-document or long-document synthesis

### Takeaway
Misattribution is a distinct and growing LLM error. In Ramprasad 2024, misattributions are 58 % of LLM referential errors against 5 % for BART. Circumstantial inferences, where the summarizer's inference is stated as source content, are 38 % of LLM errors. In the largest real-world audit (EBU/BBC, Oct 2025, 2,709 responses), sourcing was the top problem (31 % significant), and journalists flagged opinion-stated-as-fact and editorialization in about 6 % each. Multi-source synthesis tends to collapse disagreement into a single "consensus" value.

### Cited Findings
- **Ramprasad et al. 2024.** Referential errors in LLM summaries are **58 % misattribution** ("erroneously attributing information or statements to the wrong source") and 42 % coreference. In BART the split is 5 % / 95 %. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)
- **Ramprasad et al. 2024.** **Circumstantial Inference is about 38 % of LLM errors** (1 % for BART). Example: GPT-4 infers that speakers are discussing "their son", which is plausible but not stated. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)
- **TofuEval** defines "Misreferencing" (a property attributed to the wrong entity) and "Stating Opinion-as-Fact" as named categories. — [TofuEval](https://arxiv.org/html/2402.13249v1)
- **FABLES.** 50.2 % of unfaithful claims needed *indirect* reasoning to refute, and 7.2 % were subjective interpretations. Examples include a summarizer's character interpretation ("torn between protecting Iris and confronting his past") that the annotator rejected. — [FABLES](https://arxiv.org/abs/2404.01261)
- **EBU/BBC "News Integrity in AI Assistants" (22 Oct 2025)** — [EBU report PDF](https://www.ebu.ch/files/live/sites/ebu/files/Publications/MIS/open/EBU-MIS-BBC_News_Integrity_in_AI_Assistants_Report_2025.pdf):
  - Sample: 22 public broadcasters, 18 countries, 14 languages; ChatGPT, Copilot, Gemini and Perplexity; 2,709 core responses.
  - 45 % of responses had at least one significant issue (Gemini 76 %, Copilot 37 %, ChatGPT 36 %, Perplexity 30 %).
  - **Sourcing** (claim not supported by the cited source, no source, or incorrect sourcing claims) was significant in 31 %; Gemini 72 %.
  - **Opinion vs fact** (clear about what is opinion and whether it is accurately attributed) was significant in 6 % (6–8 % per assistant). In one example, Copilot stated as fact a politician's interview opinion about NATO.
  - **Editorialization** (opinions introduced or attributed to the news organisation) was significant in 6 %. Direct quotes had significant issues in 12 % of the 1,053 responses containing one (Gemini 20 %, Copilot 4 %), including fabricated or altered quotes.
  - In the BBC-only comparison with the Feb 2025 round, significant issues of any kind fell from 51 % to 37 %, and fact/opinion problems from 12 % to 3 %.
- **Multi-document conflation.** On DiverseSumm, a claim-anchored method surfaced 61 % of inter-source conflicts and attributed each side correctly 73 % of the time. An end-to-end LLM surfaced only 18 %, "typically reporting one consensus value". This is a single preprint, and the baselines were set by the authors. — [CAMS, arXiv 2606.23989](https://arxiv.org/abs/2606.23989)
- **Summary of a Haystack (Laban et al. 2024)** scores insight coverage and citation F1 over 100-document haystacks. I did not retrieve per-model numbers. A later study found that models forget citation instructions in multi-turn settings. — [arXiv 2407.01370](https://arxiv.org/abs/2407.01370); [arXiv 2505.06120](https://arxiv.org/abs/2505.06120)
- **Superseded and current figures mixed (closest analogues).**
  - The CONFLICTS benchmark (Cattan et al., Google, 2025) defines "Outdated Information" as a conflict type, with 62 of 458 instances. Expected behaviour: prioritise the newer information and note that the older source is outdated. LLMs often fail to resolve conflicts appropriately. Telling the model the gold conflict type improves adherence by about 24 points. — [arXiv 2506.08500](https://arxiv.org/abs/2506.08500)
  - EBU: "One of the most common issues was outdated information." Copilot asserted Francis was Pope while also stating "He died on April 21, 2025", mixing pre- and post-update facts in one answer. — [EBU report](https://www.ebu.ch/files/live/sites/ebu/files/Publications/MIS/open/EBU-MIS-BBC_News_Integrity_in_AI_Assistants_Report_2025.pdf)
  - ConflictBank (7.4M claim-evidence pairs) includes "temporal" conflicts. Models prefer evidence that matches their prior beliefs. — [Lacuna summary (aggregator)](https://lacuna.tiptreesystems.com/work/conflictbank-a-benchmark-for-evaluating-the-influence-of-knowledge-conflicts-in/wrk_bb7dbe015da4b1ee55229fb7f4febf64)

### Inferences
- "Summarizer's own interpretation credited to the source author" combines two LLM-characteristic categories: circumstantial inference (making the inference) and misattribution (placing it in the source's mouth). Ramprasad shows that both are *more* prevalent in LLMs than in older models, which fits the observation that the summaries otherwise look polished.
- Mixing pre- and post-correction figures has no dedicated summarization benchmark. The research treats it as a retrieval knowledge-conflict problem ("outdated information"). The documented failure is *flattening*: one value is reported, or both are reported without marking which supersedes. In a notes tool, if a correction is a separate document or a later section, the summarizer would need to be told explicitly that a supersession relation exists. CONFLICTS shows naming the conflict type helps substantially, by about 24 points.

### Gaps
- No study found that quantifies "interpretation attributed to the author" in summaries of research or scientific writing specifically.
- No quantitative study found of pre- and post-correction mixing (errata, revised figures) in document summarization.
- SummHay citation scores by model were not retrieved.

---

## Q6. Inter-annotator agreement on faithfulness labels, and how it drops for interpretive versus factual errors

### Takeaway
Agreement is high when the error is synthetic or lexically defined: SummEdits κ ≈ 0.9; Peters's generalization coding κ 0.79–0.95. It is moderate for binary factual or not-factual judgments on real summaries (κ 0.34–0.62). It falls to fair or moderate when annotators must assign an error *type* (FRANK α-equivalent κ 0.39), or judge *impact or severity* (κ 0.25). Disagreement concentrates on plausible, borderline and interpretive errors, the class at issue here. Fine-grained, clause-level and evidence-cited protocols raise agreement.

### Cited Findings
- **FRANK (2021).** Binary factual/non-factual: Fleiss κ = 0.58 (91 % majority agreement) over 4,942 sentences. Error-category assignment, where all three annotators agreed the sentence was non-factual: **κ = 0.39** (73.9 %). Crowd majority versus expert: Cohen κ = 0.86. Prior work (Falke et al. 2019) had κ = 0.65 between crowd and expert, at most 0.74 even with 9+ workers. — [FRANK](https://arxiv.org/abs/2104.13346)
- **TofuEval (2024).** Factual consistency Cohen κ = 0.42 (MediaSum) and 0.34 (MeetingBank). Relevance κ = 0.25–0.37. Error-type assignment reached Fleiss κ = 0.78 *after* pilot rounds. Agreement on several dimensions rose from about 0.1 to 0.3 with extra training. — [TofuEval](https://arxiv.org/html/2402.13249v1)
- **FABLES (2024).** 91.3 % raw agreement, Cohen κ = 0.621 on 115 overlapping claims. Annotators had read the whole book and cited evidence. — [FABLES](https://arxiv.org/abs/2404.01261)
- **Ramprasad et al. 2024.** Span-level inconsistency agreement measured as pairwise F1 was 66.94 %. Error categorisation was done by a single expert linguist, so category IAA was not measured. — [arXiv 2406.03487](https://arxiv.org/abs/2406.03487)
- **Severity study (Dec 2026).** Implausibility κ = 0.48 and **impact κ = 0.25**. Span-level F1 across annotator pairs was 0.44–0.51. Spans flagged by all three annotators averaged implausibility 0.83 and impact 0.88; spans flagged by one annotator averaged 0.58 and 0.68. Agreement rises with severity, and disagreement clusters on borderline or benign cases. LLM judges' recall on *high-impact* spans fell from 0.50 (implausible) to 0.32 (somewhat plausible) to 0.28 (plausible). — [arXiv 2612.11636](https://arxiv.org/abs/2612.11636)
- **Hedge studies.**
  - Du et al. 2026: human κ = 0.61 on uncertainty-preservation labels. — [arXiv 2606.18471](https://arxiv.org/abs/2606.18471)
  - Baradziej 2026: two LLM judges κ = 0.55 with each other, but only κ = 0.26 with the deterministic lexicon measure. A single human agreed with the automatic labels at κ = 0.60 on 24 pairs. — [Frontiers 2026](https://www.frontiersin.org/journals/language-sciences/articles/10.3389/flang.2026.1953328/full)
- **Generalization coding (Peters & Chin-Yee).** Cohen κ 0.79–0.95, using operational, lexical criteria (quantifier, tense, recommendation form). — [PMC12042776](https://pmc.ncbi.nlm.nih.gov/articles/PMC12042776/)
- **SummEdits.** IAA about 0.9 Cohen κ, achieved by making errors synthetic, atomic edits of verified-consistent seed summaries. — [SummEdits](https://aclanthology.org/2023.emnlp-main.600/)
- **LongEval (Krishna et al., EACL 2023, Outstanding Paper).** After surveying 162 long-form summarization papers, the authors find that fine-grained (clause-level) faithfulness judgments reduce inter-annotator variance relative to coarse whole-summary scores. They recommend FINE over COARSE. Annotating 50 % of units correlates 0.89 Kendall τ with full annotation. A third party reports an SD drop from 18.5 to 6.8 on SQuALITY; this was not verified in the paper text. — [LongEval, ACL Anthology](https://aclanthology.org/2023.eacl-main.121/)
- **Automatic raters on subtle errors.**
  - FABLES: the best LLM rater (Claude-3-Opus with the whole book) reached F1 0.582 on unfaithful claims versus 0.955 on faithful ones. GPT-4-Turbo reached 0.386. The authors call this "too poor" for reliable auto-rating. — [FABLES](https://arxiv.org/abs/2404.01261)
  - TofuEval: LLM evaluators lag non-LLM metrics on every non-extrinsic error type. — [TofuEval](https://arxiv.org/html/2402.13249v1)

### Inferences
- The rough gradient across these studies is a synthesis, not a single study's comparison:
  - synthetic or lexical errors: κ ≈ 0.8–0.9
  - binary "is this sentence supported": κ ≈ 0.35–0.6
  - which error type it is: κ ≈ 0.4 untrained, about 0.8 after heavy training
  - how much it matters, or interpretive impact: κ ≈ 0.25
- Interpretive errors (framing, scope, attribution of inference) sit in the low-agreement zone. A 20–50 % misframing rate from a *single* independent auditor therefore carries real label noise. Two auditors would likely disagree on a substantial minority of items, especially the borderline "plausible" ones.
- Two levers raise agreement in the literature: making the criterion lexical or operational (Peters's three markers, hedge-lexicon alignment), and annotating fine-grained with cited evidence (LongEval, FABLES). Both fit an audit protocol in which each flagged item must quote the source qualifier that was dropped or hardened.
- LLM auditors are weakest on plausible, high-impact errors, the very ones that matter. LLM-only auditing would likely miss a large share of misframings (recall about 0.3 on plausible high-impact spans in the severity study).

### Gaps
- No study found reports agreement *separately* for scope-overgeneralization, hedge-hardening and misattribution labels on the same data. The gradient above is assembled across studies with different κ variants, units and domains, so it is not a controlled comparison.
- FRANK's Krippendorff α is from memory, not confirmed. FRANK reports Fleiss κ for both the binary and the category agreement in the section read here.
- LongEval's exact variance-reduction numbers were not confirmed in the primary text.
