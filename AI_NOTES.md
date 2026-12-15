# AI Notes

I used Claude Code to assist with implementation, debugging, optimization and documentation. Throughout the development process, I reviewed its suggestions and evaluated the generated solutions against the assignment requirements.

## 1. AI Mistakes and Corrections

### Mistake 1: Incorrect assumption about model reasoning

Claude initially assumed that reasoning could be disabled in the local `qwen3:4b` model by setting `think=False`.

During evaluation, six answers reached the 400-token output limit. Inspection of the generated responses revealed that the model's internal reasoning was leaking into customer-facing answers.

The downloaded model was a thinking-specific variant that did not support disabling reasoning as expected.

To resolve this, we switched to `qwen3:4b-instruct-2507-q4_K_M`, a non-thinking variant, and reran the evaluation. This eliminated reasoning leakage and produced shorter customer-facing responses.

### Mistake 2: Incorrect latency measurement

The initial latency measurement included the time spent waiting for Groq's API rate limits.

During benchmarking, the first answer showed a latency of approximately 866 seconds, even though the actual successful request took only 1.01 seconds.

This was identified while reviewing the generated benchmark results. We corrected the timing logic to measure the successful API request separately from rate-limit waiting time, making the inference latency comparison more meaningful.

### Mistake 3: Insufficient answer-quality evaluation

The initial keyword-based evaluation incorrectly marked a pregnancy-related answer as good because it contained a recommendation to consult a doctor, despite also claiming that cold brew was generally safe during pregnancy.

This violated the knowledge base's medical safety policy.

After reviewing the generated answer, I approved changes to the system prompt and instructed Claude to strengthen the evaluation criteria by adding prohibited phrases such as `is safe`, `generally safe`, and `safe to consume`.

The subsequent evaluation produced more appropriate medical responses. However, keyword-based evaluation still has limitations and cannot reliably detect every semantic contradiction. Manual verification remains necessary.

## 2. Independent Decision Against AI's Suggestion

### Using the same model for a fair benchmark

Claude initially suggested switching only the optimized chatbot to the non-thinking Qwen3 instruct model while retaining the thinking model for the baseline.

This produced an estimated cost reduction of approximately 85%, but the comparison included differences in model behavior rather than measuring only the chatbot optimizations.

I decided to rerun the baseline using the same instruct model as the optimized version while preserving the baseline's original prompt and full knowledge base.

Although this reduced the reported estimated cost savings to approximately 68%, it provided a more controlled and meaningful comparison.

I prioritized honest measurement and reproducibility over reporting a larger percentage of cost reduction.

## 3. Evaluation Limitations

The final benchmarks were performed locally using Ollama. The estimated monetary costs were calculated using Groq's GPT-OSS 20B token pricing and therefore represent projected costs rather than actual API expenditure.

The automated answer-quality checks are useful for regression testing but are not a substitute for manual review.