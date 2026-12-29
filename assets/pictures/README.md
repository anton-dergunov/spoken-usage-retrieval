# Pictures

The pictures in the README and on the project's card on the blog. Each is a page of 960×600 rendered
at twice that, 1920×1200, with the palette and typefaces of the web demo.

| File | Shows |
| --- | --- |
| `overview` | The lead: the web demo, and the parts of the project with one number each |
| `pipeline` | The stages, from captions to playback |
| `ranking` | One word's first five results before and after, and the measurements |
| `judging` | How the clips were graded, and how far the grades can be trusted |
| `passages` | One stretch of speech cut two ways, and the comparison of methods |
| `languages` | Search in scripts that do not separate words |
| `speech` | Three experiments with speech models |
| `experiments` | Eight experiments as question, measurement and decision |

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
