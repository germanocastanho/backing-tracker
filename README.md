# 🎼 Backing Tracker

This project downloads a YouTube audio track, converts it to MP3, submits it to MVSEP
using the fixed **MVSep Organ** model, and saves the Hammond and backing-track stems.
The source MP3, Hammond stem (`*_organ.mp3`), and backing track (`*_other.mp3`) are
written to `output/`.

<p align="center">
  <img src="assets/hammond.jpg" alt="Hammond" width="800">
</p>

# ✨ Main Features

- **YouTube audio extraction**: downloads a valid source track from a YouTube URL.
- **MVSEP integration**: sends the file to the MVSEP API using the Hammond model.
- **Stem export**: stores the Hammond and remaining-instruments stems in `output/`.

# ✅ Prerequisites

- Python 3.12+ installed on your machine
- Dependency manager `uv` (recommended)
- `ffmpeg` installed on your machine
- MVSEP api key available at [https://mvsep.com](https://mvsep.com)

# ⚙️ Local Installation

```bash
# Clone the repository
git clone https://github.com/germanocastanho/backing-tracker
cd backing-tracker/

# Create a venv (optional)
uv venv .venv
source .venv/bin/activate

# Install dependencies
uv pip install -r requirements.txt

# Set your api key
export MVSEP_API_TOKEN="your-mvsep-key"
```

# 🚀 Getting Started

```bash
uv run main.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

# 📜 Libre Software

If you have ideas for improvements or new features, please open an issue or submit a
pull request. Make sure to follow the existing code style and include tests for any new
functionality. Licensed under the GNU GPL v3, so you are free to use, modify, and
distribute this software. Please refer to the [LICENSE](LICENSE) for more!
