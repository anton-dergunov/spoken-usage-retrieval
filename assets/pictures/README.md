# Pictures

The pictures in the README and on the project's card on the blog. Each is a page of 960×600 rendered
at twice that, 1920×1200, with the palette and typefaces of the web demo.

| File | Shows |
| --- | --- |
| `overview` | The web demo, and the six steps of the system |
| `pipeline` | System architecture: indexing, search, playback |
| `features` | The 13 signals tested as ranking features |
| `ranking` | The ranking models compared, and one word's first five results before and after |
| `judging` | The LLM judge and its agreement with human labels |
| `selection` | Tuning the prompt that selects a clip, from the repository of Acervo |
| `passages` | Sentence segmentation: the methods compared |
| `languages` | Word search in 19 languages: tokenization and lemmatization |
| `alignment` | One real clip from the caption stream to the word-aligned translation |
| `speech` | Three experiments with speech models |
| `experiments` | Nine experiments as question, result and decision |

They are for somebody who has never heard of this project and gives each one a minute. So a title is the plain technical name of what was done, every model and metric is named, and a number stands beside what it is compared with.

**The numbers are copied from the reports**, and each `.html` names its report in its opening comment.
When a report changes, change the picture and its alt text in the README too.

```bash
npm ci --prefix web                       # the fonts, and Playwright for the capture
assets/pictures/render.sh                 # every picture, or the names given
```

`shots/demo.png` is a capture of the web demo on a real corpus, taken with
`node assets/pictures/capture.mjs` while `speech-retrieval serve` runs. It shows the demo as it is,
except that its heading is left out and its three selectors stand in one row. The clip is named in
`capture.mjs`; with another corpus, name one that it holds. Its translation is written by the
configured language model the first time.

Both scripts need Google Chrome, and `pngquant` to keep the files small.
