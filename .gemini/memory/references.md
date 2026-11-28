# References

Each entry should list a reference (with a URL) which also has an included LaTeX-compatible IEEE-formatted citation. Finally, each reference should document what part of the project it is applicable to and why the agent chose to reference it.

## R-000: <one-line reference>
- **Citation:** LaTeX-compatible IEEE-formatted citation
- **Source Type:** Primary/Secondary/Tertiary
- **Justification:** short explanation of resolution/decision


## R-001: GitSkills Dataset
- **Citation:** `@inproceedings{gitskills2027,
  author    = {Destefanis, Giuseppe and Graziotin, Daniel and Vaccargiu, Matteo and Ortu, Marco},
  title     = {GitSkills: A Dataset of Agent Skills on GitHub},
  year      = {2027},
  isbn      = {},
  publisher = {IEEE},
  address   = {Piscataway, NJ, USA},
  url       = {https://arxiv.org/abs/2608.10906},
  doi       = {https://doi.org/10.48550/arXiv.2608.10906},
  booktitle = {Proceedings of the 24th International Conference on Mining Software Repositories},
  pages     = {To Appear},
  numpages  = {},
  location  = {Dublin, Ireland},
  series    = {MSR '27}
}`
- **Source Type:** Primary
- **Justification:** GitSkills dataset (`mvaccargiu/gitskills`, HF revision `ebab17454a7c236f8f26b183567f1a126f42e3f8`) used for agent skill Size, Churn, Age, Clone Coverage, and Readability metrics.

## R-002: The Stack Dataset (bigcode/the-stack)
- **Citation:** `@article{kocetkov2022stack,
  author  = {Kocetkov, Denis and Li, Raymond and Ben Allal, Loubna and Li, Jia and Mou, Chenghao and Mu{\\~n}oz Ferrandis, Carlos and Jernite, Yacine and Mitchell, Margaret and Hughes, Sean and Wolf, Thomas and Bahdanau, Dzmitry and von Werra, Leandro and de Vries, Harm},
  title   = {The Stack: 3 TB of Permissively Licensed Source Code},
  journal = {Transactions on Machine Learning Research},
  year    = {2023},
  url     = {https://huggingface.co/datasets/bigcode/the-stack}
}`
- **Source Type:** Primary
- **Justification:** Non-deduplicated source-code corpus (`bigcode/the-stack`, HF revision `153f6301d232928d7f90d09b37fceb4fadc2c950`) used for Size, Clone Coverage, Readability, and blobless GitHub clone Churn/Age.

## R-003: SonarSource Cognitive Complexity
- **Citation:** `@techreport{campbell2018cognitive,
  author      = {Campbell, G. Ann},
  title       = {Cognitive Complexity: A New Way of Measuring Understandability},
  institution = {SonarSource},
  year        = {2018},
  url         = {https://www.sonarsource.com/docs/CognitiveComplexity.pdf}
}`
- **Source Type:** Primary
- **Justification:** Authoritative definition for source-code Readability (`cognitive_complexity`) implemented via `complexipy` (Python) and `tree-sitter` (Tier B languages).

## R-004: World of Code (WoC)
- **Citation:** `@inproceedings{ma2019world,
  author    = {Ma, Yuxing and Bogart, Chris and Amreen, Sadika and Zaretzki, Russell and Mockus, Audris},
  title     = {World of Code: An Infrastructure for Mining the Universe of Open Source VCS Data},
  booktitle = {Proceedings of the 16th International Conference on Mining Software Repositories (MSR)},
  year      = {2019},
  pages     = {143--154},
  publisher = {IEEE},
  url       = {https://worldofcode.org/}
}`
- **Source Type:** Primary
- **Justification:** Initially planned as Dataset 3 (`D-001`) for source-code Churn and Age before being superseded by blobless GitHub clones (`D-010`) due to WoC API key generation obstacles.

## R-005: Software Heritage Archive
- **Citation:** `@inproceedings{dicosmo2017software,
  author    = {Di Cosmo, Roberto and Zacchiroli, Stefano},
  title     = {Software Heritage: Why and How to Preserve Software Source Code},
  booktitle = {Proceedings of the 14th International Conference on Digital Preservation (iPRES)},
  year      = {2017},
  url       = {https://archive.softwareheritage.org/api/1/}
}`
- **Source Type:** Primary
- **Justification:** Evaluated as an alternative VCS history archive during `Q-010`/`L-005`; ruled out for `N=5,000` per-file history due to the `120 req/hr` anonymous REST limit and lack of path-filtered commit logs.

## R-006: Analysis & Metric Libraries (tiktoken, datasketch, complexipy, tree-sitter, SciPy, Matplotlib)
- **Citation:** `@misc{project_tooling_2026,
  title = {Python Analysis Stack: tiktoken (cl100k\_base), datasketch (MinHash), complexipy, tree-sitter, SciPy (ks\_2samp, wasserstein\_distance), and Matplotlib},
  year  = {2026},
  url   = {https://pypi.org/}
}`
- **Source Type:** Secondary
- **Justification:** Standardized open-source libraries implementing BPE tokenization (Size), MinHash Jaccard estimation (Clone Coverage), SonarSource Cognitive Complexity (Tier A/B Readability), statistical testing (KS/Wasserstein/Holm), and publication-quality plotting (Figures 1–3b).

