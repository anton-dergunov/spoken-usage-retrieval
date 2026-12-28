# Postponed plans

Set aside on 26 December 2026. None of this is needed now, and nothing in the [roadmap](../README.md) waits for it. The plans stay here, rather than only in Git
history, because they hold measured decisions that would be expensive to find again. Before taking one up, check its facts: they describe December 2026.

**Why.** All five serve one thing: running audio models on the server, a home NAS that has other work to do. Chinese was the only language that seemed to need this, because
YouTube does not recognize Mandarin. It turned out not to:

- The times of the creators' caption lines are nearly as good as forced alignment ([evidence](../../experiments/chinese-word-timing/README.md)), and cost nothing.
  The player uses them since version 0.9.0. That was measured mostly on fast channels; [Plan 40](../40-chinese-word-times.md) checks the slower ones.
- There are enough channels with Chinese captions that suit the owner, a beginner ([evidence](../../experiments/corpus-growth/README.md#easier-chinese-channels)).

| Plan | What would bring it back |
| --- | --- |
| [35 · Chinese speech recognition](35-chinese-speech-recognition.md) | Wanting Chinese channels that have no captions, such as street interviews by Mandarin Corner. |
| [34 · Target-language speech spans](34-target-language-speech-spans.md) | Plan 35, whose first step it is. |
| [36 · Job queue](36-job-queue.md) | Plan 35, or any other job that takes hours and must survive a restart. |
| [29 · Forced alignment](29-forced-alignment.md) | Videos that we recognize ourselves, a highlight that must be exact within 0.2 seconds, or a bad result for slow Chinese speech in [Plan 40](../40-chinese-word-times.md). |
| [30 · Deployment portability](30-deployment-portability.md) | Any of these on the server. |
