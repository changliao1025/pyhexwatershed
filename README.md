# HexWatershed

<p align="center">
  <img src="https://raw.githubusercontent.com/changliao1025/pyhexwatershed/main/docs/_static/hexwatershed_logo.png" alt="HexWatershed Logo" width="240">
</p>

[![DOI](https://zenodo.org/badge/235201194.svg)](https://zenodo.org/badge/latestdoi/235201194)
[![License](https://img.shields.io/badge/license-BSD%203--Clause-blue.svg)](https://github.com/changliao1025/pyhexwatershed/blob/main/LICENSE.md)
[![Documentation](https://readthedocs.org/projects/hexwatershed/badge/?version=latest)](https://hexwatershed.readthedocs.io/en/latest/)

> A mesh-independent flow direction model for hydrological models.

## Overview

This Python package provides a Python interface to the underlying [HexWatershed](https://github.com/changliao1025/hexwatershed) C++ model. `HexWatershed` has been compiled and tested on 64-bit Linux and macOS platforms.

## Installation

1. Ensure you have a C++ compiler and `cmake` installed.
2. Build the HexWatershed C++ backend and place the binary under the `bin` path.
3. Install the Python package using `conda`:

```bash
conda install -c conda-forge hexwatershed
```

For detailed installation instructions, please refer to the [documentation](https://hexwatershed.readthedocs.io/en/latest/).

## Quick Start

Please use the [hexwatershed_tutorial](https://github.com/changliao1025/hexwatershed_tutorial) repository to run the example workflows.

## Documentation

Full documentation, installation guides, and references are available at [https://hexwatershed.readthedocs.io/en/latest/](https://hexwatershed.readthedocs.io/en/latest/).

## Citation

Several publications describe the algorithms used in `HexWatershed` in detail. If you make use of `HexWatershed` in your work, please cite:

### Scientific Publications

- Liao, C., Zhou, T., Xu, D., Tan, Z., Bisht, G., Cooper, M. G., et al. (2023). Topological relationship-based flow direction modeling: Stream burning and depression filling. *Journal of Advances in Modeling Earth Systems*, 15, e2022MS003487. https://doi.org/10.1029/2022MS003487
- Liao, C., Zhou, T., Xu, D., Cooper, M. G., Engwirda, D., Li, H.-Y., & Leung, L. R. (2023). Topological relationship-based flow direction modeling: Mesh-independent river networks representation. *Journal of Advances in Modeling Earth Systems*, 15, e2022MS003089. https://doi.org/10.1029/2022MS003089
- Liao, C., Zhou, T., Xu, D., Barnes, R., Bisht, G., Li, H.-Y., Tan, Z., et al. (2022). Advances in hexagon mesh-based flow direction modeling. *Advances in Water Resources*, 160, 104099. https://doi.org/10.1016/j.advwatres.2021.104099
- Liao, C., Tesfa, T., Duan, Z., & Leung, L. R. (2020). Watershed delineation on a hexagonal mesh grid. *Environmental Modelling & Software*, 128, 104702. https://doi.org/10.1016/j.envsoft.2020.104702

### Software

- Liao, C., & Cooper, M. G. (2023). PyFlowline: a mesh independent river network generator for hydrologic models. *Journal of Open Source Software*. https://doi.org/10.21105/joss.05446
- Liao, C. (2022). Pyflowline: a mesh independent river network generator for hydrologic models. Zenodo. https://doi.org/10.5281/zenodo.6407299
- Liao, C. (2022). HexWatershed: a mesh independent flow direction model for hydrologic models (0.1.1). Zenodo. https://doi.org/10.5281/zenodo.6425881

For a full list of references, please refer to the [documentation](https://hexwatershed.readthedocs.io/en/latest/).

## Acknowledgments

This work was supported by the Earth System Model Development program areas of the U.S. Department of Energy, Office of Science, Office of Biological and Environmental Research as part of the multi-program, collaborative Integrated Coastal Modeling (ICoM) project.

A portion of this research was performed using `Earth System Numerical Simulation Facility` Research Computing at Institute of Atmospheric Physics, Chinese Academy of Sciences.

## License & Disclaimer

Copyright © 2022, Battelle Memorial Institute.
Copyright © 2026, Institute of Atmospheric Physics, Chinese Academy of Sciences (IAP).
Licensed under the **BSD 3-Clause License** — see [LICENSE.md](https://github.com/changliao1025/pyhexwatershed/blob/main/LICENSE.md) for the full terms and conditions.

**Disclaimer:**
THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDERS OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
