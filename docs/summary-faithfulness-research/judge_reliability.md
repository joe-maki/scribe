# Reliability of LLMs as judges/auditors of summary faithfulness, and why audit-and-revise loops fail to converge

Scope note: compiled 2026-12-14. Context: an LLM wrote cited summaries; three successive fresh LLM auditors flagged 9/47, 12/24 and 16/32 items unfaithful; each fix round added new errors (some taken from the auditor's own suggested wording); two auditors read the same source sentence in opposite directions. Numbers and citations were always exact; the errors were framing errors (scope, hedging, attribution, omission). Primary sources were read in full text where marked "(full text read)". Otherwise the claim rests on the abstract or a search summary and is flagged.

## Q1. How accurate are LLM judges / NLI checkers on faithfulness benchmarks, especially for subtle or interpretive errors?

### Takeaway
On benchmarks of ordinary errors, the best LLM judges and specialized checkers reach about 72–80% balanced accuracy (BAcc), where 50% is chance. On benchmarks built from subtle, interpretive or hard-to-detect errors, they fall to about 50–68%, close to chance. This holds for faithfulness benchmarks built from modern-LLM summaries (FaithBench), from main-topic dialogue summaries (TofuEval) and from book-length narratives (FABLES). Detectors catch outright contradictions, negations and inserted facts much more reliably than "nuanced meaning shift", "opinion stated as fact", tense or modality errors, or claims refutable only by indirect reasoning. The user's failures (scope, hedging, attribution, omission) fall in the categories where judges are weakest.

### Cited Findings
**LLM-AggreFact (Tang, Laban & Durrett; arXiv Apr 2024, EMNLP 2024): 11 human-labeled grounding datasets**
- Average BAcc in the original paper: GPT-4 75.3, Claude-3 Opus 74.1, Mistral-Large 73.4, Claude-2.1 70.7, Gemini-Pro 66.2. Specialized checkers: MiniCheck-FT5 (770M) 74.7, AlignScore 70.4. MiniCheck-FT5 is called ">400x cheaper than GPT-4": about $0.24 vs $107 for the 13K-item test set. — [Tang et al. 2024, MiniCheck/LLM-AggreFact](https://arxiv.org/html/2404.10774v2)
- Current leaderboard, no update date shown when fetched 2026-12. The top systems sit at 79.0–79.5 average BAcc (GauntletScore, nimble-v4-max 27B, Decido-1, Clef), followed by Bespoke-MiniCheck-7B 77.4, Claude-3.5 Sonnet 77.2, Mistral-Large 2 76.5, gpt-4o-2024-05-13 75.9, Qwen2.5-72B 75.6, MiniCheck-Flan-T5-L 75.0, Llama-3.3-70B 74.5, Llama-3.1-405B 74.4 and QwQ-32B-Preview 71.8. The board lists no o1/o3/GPT-5/Gemini or recent Claude entries. The ceiling has moved only about 4 points in 18 months. On the hardest subset (ExpertQA), every system scores 58–61. — [LLM-AggreFact leaderboard](https://llm-aggrefact.github.io/)
- Per-dataset spread on the leaderboard: summarization subsets score in the high 60s to low 80s (e.g. Claude-3.5 Sonnet: AggreFact-CNN 67.6, XSum 75.1, MediaSum 73.4, MeetingBank 84.6). Even the "easy" news-summary sets leave about 1 in 4–1 in 3 errors misjudged. — [LLM-AggreFact leaderboard](https://llm-aggrefact.github.io/)

**SummEdits (Laban et al.; arXiv May 2023, EMNLP 2023): 10 domains of seed summaries with minimal edits** (full text read)
- Estimated inter-annotator agreement is about 0.9, so the task is well defined for humans. Most LLMs scored "close to random chance". Overall BAcc: GPT-4 82.4, GPT-3.5-turbo 71.3, PaLM2-bison 69.0, Claude v1.3 59.8, Vicuna-13B 56.1; specialized QAFactEval 65.7, SummaC 58.8. Estimated human performance was 90.9. — [Laban et al. 2023, SummEdits](https://arxiv.org/pdf/2305.14540)
- By edit type, all models detect negation insertions best. Entity modifications and antonym swaps have the lowest detection rates across the board. — [Laban et al. 2023](https://arxiv.org/pdf/2305.14540)

**TofuEval (Tang et al.; arXiv Feb 2024, NAACL 2024): topic-focused dialogue summaries, sentence-level human labels** (full text read)
- Sentence-level BAcc, main-topic vs marginal-topic. GPT-4: 64.9 vs 80.2 (MediaSum) and 67.5 vs 90.3 (MeetingBank). GPT-3.5-Turbo: 61.6 / 68.9 / 56.0 / 65.0. Open-source LLMs (Vicuna, WizardLM 13–33B) score 48–62, "barely better than the baseline". Non-LLM AlignScore (69.2 on MediaSum main) beat GPT-4 there. — [Tang et al. 2024, TofuEval](https://arxiv.org/pdf/2402.13249)
- All evaluators are "about 10% worse" on main-topic summaries. GPT-4's gap is 10–20 points, because main-topic summaries contain fewer extrinsic (made-up) facts, the error type detectors catch best. For main-topic summaries, performance is "quite close to baseline performance which always predicts inconsistent or consistent". — [TofuEval](https://arxiv.org/pdf/2402.13249)
- The error taxonomy explicitly includes the user's error classes: "Nuanced Meaning Shift" ("twists information from the source material in a subtle way"), "Stating Opinion as Fact", "Tense/Modality Error" (can/may/must mismatch, i.e. hedging), "Reasoning Error" and "Mis-Referencing" (attribution to the wrong entity). For every type except extrinsic information, LLM evaluators have much lower recall than non-LLM metrics. GPT-3.5 catches only about 50% even of extrinsic-information errors. — [TofuEval](https://arxiv.org/pdf/2402.13249)
- Asking the LLM to explain its verdict does not improve binary accuracy and lowers run-to-run agreement. In a small check (20 sentences), GPT-4's explanations were judged correct 80% of the time, GPT-3.5's 50% and open models' 40–60%. — [TofuEval, Appendix H / Table 10–11](https://arxiv.org/pdf/2402.13249)

**FaithBench (Bao et al.; arXiv Oct 2024, NAACL 2025): summaries from 10 modern LLMs on which existing detectors disagree, labeled by experts** (full text read)
- All detectors are "near 50%" BAcc: GPT-4-Turbo 57.65, GPT-4o 56.29, GPT-4 53.45, GPT-3.5-Turbo 44.91 (below chance), HHEM-2.1 55.68, MiniCheck-RoBERTa-L 55.03, MiniCheck-Flan-T5-L 50.50, True-NLI 50.62. — [Bao et al. 2024, FaithBench](https://arxiv.org/abs/2410.13210)
- Caveat (selection effect): samples were chosen *because* detectors disagreed on them, which pushes detector scores down by construction. The paper itself warns that results "are only true for the challenging samples". — [FaithBench](https://arxiv.org/abs/2410.13210)
- Even the summarizers with the fewest hallucinations had "unwanted" hallucinations in 39–49% of these hard samples (GPT-4o 39.3%, Claude-3.5-Sonnet 49.2%). Claude-3.5-Sonnet had the most "benign" (gray-area) hallucinations, 21.3%. — [FaithBench](https://arxiv.org/abs/2410.13210)

**FaithJudge (Tamber et al., Vectara; arXiv May 2025, EMNLP 2025 Industry)**
- The paper re-evaluates zero-shot judges on FaithBench (accuracy / F1): GPT-4o 62.5–65.9 depending on prompt, o3-mini-high 63.3–68.8, Llama-3.3-70B 58.9–66.6, Bespoke-MiniCheck-7B 55.7–60.1, HHEM-2.1-Open 52.6–66.7. Reasoning models help only a few points zero-shot. — [Tamber et al. 2025](https://arxiv.org/html/2505.04847)
- Giving the judge the other 9 *human-annotated* summaries of the same article as in-context examples raised o3-mini-high to 84.0 accuracy / 82.1 F1 and GPT-4o to 79.5. A 3-model majority vote (80.7) did not beat the single best judge. Implication: the big gains come from human labels on the same source, not from a stronger judge or more judges. — [Tamber et al. 2025](https://arxiv.org/html/2505.04847)

**FABLES (Kim et al.; arXiv Apr 2024, COLM 2024): book-length summaries, 3,158 claims annotated by readers of the books** (full text read)
- Unfaithful-claim rates by summarizer: Claude-3-Opus 2.1%, GPT-4 4.55%, GPT-4-Turbo 7.64%, GPT-3.5-Turbo 11.26%, Mixtral 11.47%. Partial support runs 6.65–17.2% on top of that. — [Kim et al. 2024, FABLES](https://arxiv.org/pdf/2404.01261)
- Of the unfaithful claims, 38.6% concern a character or relationship *state* and 31.5% concern events. 50.2% need *indirect reasoning* to refute, 36.8% are directly refutable, 7.2% are "subjective" and 5.7% are "extra info". — [FABLES Table 3](https://arxiv.org/pdf/2404.01261)
- The best auto-rater, Claude-3-Opus given the entire book, reached only 0.582 F1 on Unfaithful claims overall (GPT-4-Turbo entire-book 0.386; BM25 retrieval 0.249). The authors conclude it "performs too poorly to be a reliable auto-rater", although decompose-then-verify had worked in easier settings. — [FABLES §5, Table 5](https://arxiv.org/pdf/2404.01261)
- Notable cell (small n, the authors say to take it "with a grain of salt"): Claude-3-Opus as rater scored F1 = 0.000 on Unfaithful claims in Claude-3-Opus's *own* summaries, and GPT-4-Turbo scored 0.109 on its own. This fits a self-preference or same-model blind-spot effect but is not proof of one. — [FABLES Table 5](https://arxiv.org/pdf/2404.01261)

**Scope / hedging errors specifically (generalization bias)**
- Peters & Chin-Yee (Royal Society Open Science, Apr 2025; arXiv 2504.00025) compared 4,900 LLM summaries of scientific texts across 10 LLMs. DeepSeek, ChatGPT-4o and LLaMA 3.3 70B overgeneralized conclusions in 26–73% of cases. LLM summaries were about 5x more likely than human-written ones to contain broad generalizations (OR 4.85, 95% CI 3.06–7.70). **Asking explicitly for accuracy or faithfulness doubled the odds of overgeneralization** compared with a plain summary request. Newer models did worse than older ones. — [Peters & Chin-Yee 2025](https://royalsocietypublishing.org/doi/pdf/10.1098/rsos.241776) (search summary of the published paper; single study)

### Inferences
- The user's error profile (exact numbers and citations; wrong scope, hedging, attribution and emphasis) is what benchmarks call nuanced meaning shift, modality error, opinion-as-fact and indirect-reasoning errors. On published evidence, current judges are closest to chance on exactly these, and well above chance on fabricated entities or numbers. A plausible per-item detection accuracy for these errors is in the 55–70% range, not the 75–80% headline LLM-AggreFact range.
- At that accuracy, three auditors flagging 9/47, 12/24 and 16/32 items is not surprising. Much of the variation across auditors is expected noise, not evidence that the summaries got worse or better between rounds.
- Peters & Chin-Yee suggest that instructions like "be faithful" or "be careful" can *increase* scope inflation. This is a single study but directly relevant to fix prompts.

### Gaps
- I found no published LLM-AggreFact numbers for the newest frontier models (GPT-5-class, Claude 4.x, Gemini 2.5/3, o3). The public leaderboard does not list them, so current state-of-the-art judge accuracy on subtle summary errors is unknown.
- DiverSumm (Zhang et al., EACL 2024) and UniSumEval were not retrieved in this pass, so no numbers are given for them.
- No benchmark isolates *attribution* errors ("X said" vs "Y said") or *hedge-strength* errors as a separate scored category with judge accuracy. TofuEval's Mis-Referencing and Tense/Modality come closest, but per-type BAcc was only shown in a figure (recall, not BAcc).

## Q2. Agreement between LLM judges, between humans, and between LLMs and humans; known judge biases

### Takeaway
Human experts themselves agree only moderately on subtle faithfulness labels: kappa/alpha of about 0.34–0.75, with first-round agreement sometimes near 0 for borderline cases. The claim that LLM judges match human-human agreement (about 80%) comes from *pairwise preference* tasks, not from fine-grained faithfulness labels. Different LLM judges agree poorly with one another on faithfulness: reported alpha runs from about 0.04 to about 0.5. A single judge is often inconsistent across its own runs, with GPT-4-class models the main exception. Documented biases include position, verbosity, self-preference, leniency and sycophancy toward the framing a user supplies. Self-preference is the one most relevant to fresh-model auditing of LLM text.

### Cited Findings
**Human-human agreement on faithfulness**
- FaithBench: Krippendorff's alpha was 0.748 for consistent vs unwanted, but fell to 0.679 when "benign" was merged with consistent and to 0.58 for 3-way labels including "questionable". "IAA for the first round can be as low as 0" before discussion. "Even experienced professionals can miss them." — [FaithBench §3.1](https://arxiv.org/abs/2410.13210) (full text read)
- TofuEval: human Cohen's kappa for factual consistency was 0.42 (MediaSum) and 0.34 (MeetingBank). Disagreements arose when annotators "erroneously labeled sentences as factually inconsistent", when the summary was incomplete, or when sentences did not directly address the topic, i.e. omission and scope again. — [TofuEval App. F.4](https://arxiv.org/pdf/2402.13249) (full text read)
- FABLES: a second annotator on two books agreed 91.3% (Cohen's kappa 0.621). "Partially supported" and "can't verify" labels were dropped from the auto-rater experiment "due to the increased subjectivity". — [FABLES App.](https://arxiv.org/pdf/2404.01261)
- SummEdits reaches an IAA of about 0.9, but only by *constructing* errors as minimal edits to verified-consistent seed summaries. Clean ground truth requires designing out ambiguity. — [SummEdits](https://arxiv.org/pdf/2305.14540)

**LLM-human agreement**
- MT-Bench / Chatbot Arena (Zheng et al., NeurIPS 2023): GPT-4 reaches ">80% agreement" with human preferences, "the same level of agreement between humans". This is for pairwise preference on chat answers, not faithfulness labels. — [Zheng et al. 2023](https://arxiv.org/abs/2306.05685)
- Thakur et al. ("Judging the Judges", arXiv Jun 2024, GEM 2025) used a deliberately unambiguous reference-based QA setup. The best judges (GPT-4 Turbo, Llama-3-70B) reached kappa 0.84 / 0.79 vs humans' 0.96. Most judges aligned poorly. Judges "tend to be lenient", and errors skew toward false positives (accepting wrong answers). The kappa figures come from v1; later versions switched to Scott's pi. — [Thakur et al. 2024](https://arxiv.org/pdf/2406.12624)
- Kamoi et al. ("Evaluating LLMs at Detecting Errors in LLM Responses" / ReaLMistake; COLM 2024): "Top LLMs like GPT-4 and Claude 3 detect errors made by LLMs at very low recall", "all LLM-based error detectors perform much worse than humans", "explanations by LLM-based error detectors lack reliability", and self-consistency or majority voting "do not improve" detection. — [Kamoi et al. 2024b](https://arxiv.org/abs/2404.03602) (abstract only; exact recall figures not retrieved)

**LLM-LLM and LLM-self agreement**
- TofuEval self-agreement over 3 runs (Cohen's kappa): GPT-4 0.90–0.96; GPT-3.5 0.44–0.59; 13–33B open models 0.00–0.54. Adding "explain your answer" cut kappa by up to 0.38 for small models. — [TofuEval Table 4](https://arxiv.org/pdf/2402.13249)
- "Evaluative Fingerprints" (arXiv 2601.05114, 2026): 9 judges × 120 items × 3 runs gave inter-judge Krippendorff's alpha = 0.042. Judges are stable individually but "not interchangeable instruments measuring a shared construct", and faithfulness is one of the dimensions where they diverge most (e.g. one judge "uniquely harsh on Faithfulness"). — [Evaluative Fingerprints](https://arxiv.org/pdf/2601.05114) (search-summary only; single 2026 preprint; domain is not text summarization)
- MÖVE German public-sector benchmark (arXiv 2606.13111, 2026): 3 judges on 200 samples gave Faithfulness alpha = 0.510. Task context "substantially affects inter-judge agreement". — [MÖVE](https://arxiv.org/pdf/2606.13111) (search-summary only; single preprint)
- "Rating Roulette" (arXiv 2510.27106): one judge's alpha across its own 3 runs was as low as 0.265, vs 0.478 between human judges. — [Rating Roulette](https://arxiv.org/pdf/2510.27106) (search-summary only)

**Biases**
- *Position bias*: "all [judges] exhibit strong position bias", most favoring the first position. *Verbosity bias*: shown for GPT-3.5 and Claude-v1. MT-Bench raised self-enhancement as possible but could not establish it ("limited data and small differences"). — [Zheng et al. 2023](https://arxiv.org/abs/2306.05685)
- *Self-preference*: Panickssery, Bowman & Feng (NeurIPS 2024 oral) studied XSum/CNN-DM summarization. Frontier LLMs prefer their own summaries, and self-recognition ability correlates linearly with self-preference strength under fine-tuning. "All models show the greatest self-preference against the human summary." — [Panickssery et al. 2024](https://arxiv.org/abs/2404.13076)
- Wataoka et al. (arXiv Oct 2024) offer an alternative mechanism: judges rate *lower-perplexity* (more familiar-to-them) text higher, whether or not they wrote it. GPT-4 shows high self-preference. — [Wataoka et al. 2024](https://arxiv.org/pdf/2410.21819) (search-summary only)
- *Intra-family bias / panels*: Verga et al. (Cohere, arXiv Apr 2024) found that a panel of 3 small judges from different families (Command R, Claude 3 Haiku, GPT-3.5) beat a single GPT-4 judge on human agreement (e.g. NQ kappa 0.763 vs 0.627). On Arena-Hard, a GPT-4 judge ranked a GPT-4 variant 2nd where humans ranked it 4th. — [Verga et al. 2024, PoLL](https://arxiv.org/abs/2404.18796) (QA tasks, not faithfulness; small set of panels)
- *Sycophancy*: Sharma et al. (Anthropic; ICLR 2024) tested five assistants. All "frequently wrongly admit mistakes when questioned", "give predictably biased feedback, and mimic errors made by the user". When challenged, models change an initially correct answer 32% (GPT-4) to 86% (Claude 1.3) of the time. Feedback on a text shifts with the user's stated liking of it. — [Sharma et al. 2023](https://arxiv.org/abs/2310.13548)
- *FlipFlop*: Laban et al. (arXiv Nov 2023) tested 10 LLMs on 7 classification tasks. A follow-up "Are you sure?" makes models flip their answer 46% of the time on average, with an average 17% accuracy drop between first and final answers. Fine-tuning cut the drop by 60% but did not remove it. — [Laban et al. 2023, FlipFlop](https://arxiv.org/abs/2311.08596)

### Inferences
- If human experts reach only kappa of about 0.34–0.68 on borderline faithfulness, there is no stable ground truth for many framing judgments. Two auditors reading the same source sentence in opposite directions is a documented property of the task, not a sign that one auditor is broken.
- "Fresh" auditors from the same model family as the writer may share its blind spots (FABLES's 0.000 own-summary F1; self-preference via familiarity or perplexity). Different-family panels reduce this bias, but evidence for panels in *faithfulness* specifically is thin: FaithJudge's majority vote did not beat the best single judge.
- Sycophancy and FlipFlop evidence predicts that a reviser handed an auditor's critique will tend to accept it and adopt its wording, whether the critique is right or wrong. This matches the user's observation of new errors that came from the auditor's suggested wording.

### Gaps
- No study was found that reports *pairwise inter-LLM-judge kappa on summary faithfulness labels* for current frontier models on a shared summarization benchmark. The inter-judge alpha figures above are from 2026 preprints in other domains, read via search summaries.
- Gu et al. 2024 (LLM-as-a-judge survey, arXiv 2411.15594) was not retrieved, so its bias taxonomy is not cited here.

## Q3. Self-correction and critique→revise loops: can LLMs self-correct, do revisions add new errors, and does a different critic help?

### Takeaway
Intrinsic self-correction, where the same LLM critiques and revises without external ground truth, does not reliably improve outputs and often degrades them. Correct content gets changed to incorrect at least as often as the reverse. Positive results in early papers (Self-Refine, Reflexion-style) mostly relied on oracle stopping signals or tasks suited to self-correction. Self-refinement improves fluency while *amplifying* the model's bias toward its own text. A stronger or external verifier helps, and the bottleneck is the verifier, not the reviser. But an LLM critic is only as good as its detection accuracy, which for subtle faithfulness errors is near chance (Q1).

### Cited Findings
- Huang et al. ("LLMs Cannot Self-Correct Reasoning Yet"; arXiv Oct 2023, ICLR 2024): accuracy before → self-correct round 1 → round 2.
  - GPT-3.5: GSM8K 75.9 → 75.1 → 74.7; CommonSenseQA 75.8 → 38.1 → 41.8; HotpotQA 26.0 → 25.0 → 25.0.
  - GPT-4: GSM8K 95.5 → 91.5 → 89.0; CommonSenseQA 82.0 → 79.5 → 80.0; HotpotQA 49.0 → 49.0 → 43.0.
  - Among changed answers, correct→incorrect changes outnumber incorrect→correct ones. Earlier reported gains depended on *oracle labels* to decide when to stop, e.g. GPT-3.5 CSQA 75.8 → 89.7 with an oracle, and "vanish" without it.
  - Multi-agent debate did no better than self-consistency with the same number of responses (83.0 vs 88.2 at 9 responses).
  - — [Huang et al. 2023](https://arxiv.org/html/2310.01798v2)
- Kamoi et al. (TACL 2024, critical survey): "no prior work demonstrates successful self-correction with feedback from prompted LLMs, except for studies in tasks that are exceptionally suited for self-correction". Self-correction "works well" with reliable external feedback or large-scale fine-tuning. Many prior studies used "unfair evaluations" that overstate it. Cross-model correction is treated as a separate category. — [Kamoi et al. 2024a](https://arxiv.org/abs/2406.01297); [TACL version](https://aclanthology.org/2024.tacl-1.78.pdf)
- Xu et al. ("Pride and Prejudice: LLM Amplifies Self-Bias in Self-Refinement"; arXiv Feb 2024, ACL 2024) studied 6 LLMs on translation, constrained generation and math. Self-refine "improves the fluency and understandability" but "amplifies self-bias". Larger models and *external feedback with accurate assessment* reduce the bias and give real gains. — [Xu et al. 2024](https://arxiv.org/abs/2402.11436)
- Zhang et al. ("Understanding the Dark Side of LLMs' Intrinsic Self-Correction"; arXiv Dec 2024, ACL 2025) tested o1, GPT-4o, GPT-3.5 and Llama. Self-correction causes "answer wavering", "prompt bias" on simple factual questions, and human-like cognitive biases ("overthinking", "perfectionism bias") on complex tasks. It frequently flips correct answers to wrong ones, and accuracy often drops after refinement. Proposed mitigations: repeating the question, few-shot SFT. — [Zhang et al. 2024](https://arxiv.org/abs/2412.14959) (search summary + abstract)
- Small Language Models Need Strong Verifiers to Self-Correct (Findings ACL 2024): with a GPT-4 verifier the fine-tuned reviser gains an average of 14.6%, but it "struggles with self-correction when subjected to a weak self-verifier". Self-correction is "bottlenecked by the verifier rather than the refiner". — [Zhang et al. 2024, ACL Findings](https://aclanthology.org/2024.findings-acl.924.pdf) (search summary)
- CRITIC (Gou et al., ICLR 2024): gains come when the model checks itself with external *tools* (search, code). "Exclusive reliance on self-correction without external feedback may yield modest improvements or even deteriorate performance." — [CRITIC](https://proceedings.iclr.cc/paper_files/paper/2024/file/fef126561bbf9d4467dbb8d27334b8fe-Paper-Conference.pdf) (search summary)
- Kamoi et al. ReaLMistake: majority voting or self-consistency among LLM detectors does not improve error detection. — [Kamoi et al. 2024b](https://arxiv.org/abs/2404.03602)

**Edits that fix one error but add another (summarization-specific)**
- SummIt (Zhang, Liu & Zhang; Findings EMNLP 2023) has ChatGPT iteratively self-evaluate and revise summaries. Its human evaluation flagged "a potential issue of over-correction". — [SummIt](https://arxiv.org/abs/2305.14835) (abstract only; magnitude not retrieved)
- FactCloze (arXiv Feb 2024) names an "Over-Correction Problem" and an "Independent Correction Problem" in summary factual-error correction. Both "introduce new factual errors". — [FactCloze](https://arxiv.org/pdf/2402.08581) (search summary)
- Earlier summary correctors had the same issue: RFEC (2022) found its seq2seq corrector "creates a significant number of new errors". FactEdit (EMNLP 2022) notes the corrector "could potentially introduce new factual errors". — [RFEC](https://arxiv.org/html/2204.08263); [FactEdit](https://arxiv.org/abs/2210.12378) (pre-LLM-era; search summaries)
- DeFacto (Liu et al., arXiv Dec 2022): a GPT-3.5 summary-editing prompt had to add "only make the necessary changes" to stop over-editing. This is anecdotal evidence that LLM revisers rewrite beyond the flagged span. — [Liu et al. 2022](https://arxiv.org/pdf/2212.09968) (search summary)

### Inferences
- The user's loop is "auditor LLM flags → reviser LLM rewrites flagged items → fresh auditor". It is a cross-model or fresh-instance version of intrinsic self-correction, with no external ground truth, so the Huang/Kamoi conditions for failure apply. The "fresh" auditor is a weak verifier for this error class (Q1), and the verifier is the bottleneck.
- Each rewrite produces new paraphrase, and paraphrase is where framing errors are born: scope inflation (Peters & Chin-Yee) and modality or attribution shifts (TofuEval). So the number of fixes is roughly the number of fresh chances to create the same class of error. Exact numbers and citations stay correct because they are copied, while framing is regenerated.
- Adopting the auditor's suggested wording compounds two documented effects: sycophantic acceptance of critique (Sharma; FlipFlop), and auditor wording that is itself an unverified paraphrase written with near-chance accuracy on this error class.

### Gaps
- I found no study that measures, for LLM-revised *summaries*, the rate of newly introduced faithfulness errors per fix (e.g. "x% of corrections introduce a new error"). The evidence is indirect: reasoning-task flip rates and pre-LLM corrector papers.
- Evidence that a *different-family* critic specifically improves summary faithfulness is thin. Cross-Refine (arXiv 2409.07123) and N-Critics (arXiv 2310.18679) exist, but their faithfulness-specific results were not retrieved.

## Q4. Multi-round auditing / iterative fact-checking: is there evidence on convergence?

### Takeaway
I found no paper that formally studies whether repeated LLM audit→revise rounds on summaries converge. The nearest evidence points to non-convergence or drift. Second self-correction rounds do not recover first-round losses. Models waver between answers across rounds. Iterated LLM rewriting drifts toward model-specific "attractors" rather than toward the source. Single-turn evaluation does not predict multi-turn behavior.

### Cited Findings
- In Huang et al., round 2 of self-correction did not restore round-1 losses: GPT-4 GSM8K 95.5 → 91.5 → 89.0; HotpotQA 49 → 49 → 43; GPT-3.5 CSQA 75.8 → 38.1 → 41.8. Without an oracle stop signal, extra rounds are at best flat. — [Huang et al. 2023](https://arxiv.org/html/2310.01798v2)
- Zhang et al. 2024 report "answer wavering" (intermediate and final answers flip across self-correction iterations) as a primary failure mode. — [Dark Side of Intrinsic Self-Correction](https://arxiv.org/abs/2412.14959)
- FlipFlop: one challenge round flips 46% of answers and costs 17% accuracy, *regardless* of whether the first answer was correct. Repeated challenge is not a truth-tracking signal. — [Laban et al. 2023](https://arxiv.org/abs/2311.08596)
- Perez et al. ("When LLMs Play the Telephone Game"; arXiv Jul 2024, later versions to Jan 2026; ICLR per Semantic Scholar, year unverified) ran transmission chains of up to 50 generations. Small single-step biases are amplified into "attractors" in toxicity, positivity, difficulty and length. Even "rephrase" instructions change text over iterations, though less than open-ended ones. "Single-turn evaluations of LLMs might not be enough." — [Perez et al. 2024](https://arxiv.org/abs/2407.04503)
- Xu et al.: self-bias is *amplified* by the self-refine loop. Repeated rounds push toward text the model rates highly, not toward the source. — [Pride and Prejudice](https://arxiv.org/abs/2402.11436)

### Inferences
- A loop converges only if the auditor's flags correlate with true errors well enough that each round removes more errors than the rewrite creates. With per-item detection near 55–70% on framing errors, false flags on correct items, and rewrites that regenerate paraphrase, the expected number of errors per round need not shrink. A random-walk-like count across rounds (9 → 12 → 16 flagged) fits the evidence. This is my reasoning, not a published result.
- Practical corollary from the literature: stop rounds on an *external* signal (human ruling, or a source-span check), not on "a fresh auditor found nothing". Huang et al.'s oracle-vs-no-oracle contrast is the clearest evidence that the stopping rule carries the gain.

### Gaps
- No direct empirical study of multi-round LLM auditing of summaries, of convergence rates, or of error-introduction-per-round was found. This is an open research gap worth stating plainly.

## Q5. When must humans remain in the loop for meaning-level judgments?

### Takeaway
The evidence supports humans as the final arbiter wherever the error class is interpretive: scope, hedging, attribution, emphasis, omission and indirect inference. On these, LLM judges are near chance, LLM judges disagree with each other, and even expert humans need a discussion round to agree. The highest-leverage human role is to supply labeled examples on the same source and to rule on gray-area items, not to re-read everything.

### Cited Findings
- FaithBench introduces "questionable" and "benign" gray-area labels because human agreement collapses on them (alpha 0.58 for the 3-way label, near 0 in round 1). This treats subjectivity as intrinsic to the task. — [FaithBench](https://arxiv.org/abs/2410.13210)
- FaithJudge: adding human span annotations for other summaries of the *same article* raised judge accuracy from about 63–69% to 84%. Human labels are the lever, used as in-context evidence rather than as a full re-review. — [Tamber et al. 2025](https://arxiv.org/html/2505.04847)
- FABLES: the best auto-rater has F1 of 0.58 on unfaithful claims. The authors needed annotators who had *read the whole book* and call detecting unfaithful claims an open problem. — [FABLES](https://arxiv.org/pdf/2404.01261)
- Kamoi et al. ReaLMistake: "all LLM-based error detectors perform much worse than humans". — [Kamoi et al. 2024b](https://arxiv.org/abs/2404.03602)
- Kamoi et al. survey: self-correction works with "reliable external feedback". In this setting that feedback is a human ruling or a verifiable check. — [Kamoi et al. 2024a](https://arxiv.org/abs/2406.01297)
- Sharma et al.: humans themselves sometimes prefer convincing sycophantic responses over correct ones, and struggle more as the misconceptions get harder. A human in the loop needs the source text in front of them, not only the summary and the auditor's argument. — [Sharma et al. 2023](https://arxiv.org/abs/2310.13548)
- Thakur et al.: judges perform well only where the task is unambiguous (human kappa about 0.96). Otherwise leniency and false positives dominate. — [Thakur et al. 2024](https://arxiv.org/pdf/2406.12624)

### Inferences
- A defensible design from this evidence:
  - (a) Use LLM or NLI checkers as *recall-oriented triage* that surfaces candidates, not as verdicts.
  - (b) Keep summary claims close to quoted source spans, so that checking becomes near-entailment, where checkers are strongest, instead of interpretation.
  - (c) Route framing judgments (scope, hedge, attribution, omission) to a human with source and claim side by side.
  - (d) Never let a fix be auto-applied in the auditor's own wording without a check against the source.
  - (e) Stop iterating on a human sign-off, not on a clean auditor pass.
- A "clean" result from a single LLM auditor is weak evidence of faithfulness for these error types, given low recall (ReaLMistake, TofuEval) and same-family blind spots (FABLES, self-preference).

### Gaps
- No controlled study was found that compares human-in-the-loop designs (triage-then-human vs full human review vs LLM-only) for summary faithfulness on cost and residual error rate.
