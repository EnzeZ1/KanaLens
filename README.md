# KanaLens

[简体中文](README_zh-CN.md)

**Read Japanese games without losing your place.** KanaLens is a Windows screenshot dictionary: drag over unfamiliar Japanese text to get hiragana readings, meanings, and example sentences with translations. Choose Chinese or English for the interface and explanations.

## How it works

1. Click the floating **あ** to show or hide the dictionary panel. Drag the button to move it.
2. Click **Capture text** or press **Ctrl + Alt + Q**, then drag a rectangle around a word or sentence.
3. Release to look it up. The panel returns to its original position, with readings, meanings, and Japanese examples.

Selection is manual: a single click does not capture a preset area. Include a little surrounding dialogue when a word has multiple readings. You can also type Japanese directly, copy results, save vocabulary, and export it as CSV.

## In game

These three original screenshots show the **Chinese interface in v0.1.3**. Chinese and English support is available from **v0.2.0**.

**1. Keep the floating button nearby.**

![The floating あ button beside Japanese game dialogue](docs/images/01-floating-button.png)

**2. Drag over the word you want to read.**

![A manually selected rectangle around 崩落](docs/images/02-drag-selection.png)

**3. Read the pronunciation, meaning, and example.**

![KanaLens displaying ほうらく, a definition, and a Japanese example for 崩落](docs/images/03-dictionary-result.png)

Game artwork shown in these screenshots belongs to its respective rights holders.

## Quick start

1. Install [64-bit Python 3.12 or 3.13](https://www.python.org/downloads/windows/), with the Python launcher or **Add Python to PATH** enabled.
2. Download and extract this repository, then double-click **`start.bat`**. First launch creates a local environment and installs dependencies.
3. Open **设置 (Settings) → 语言 / Language** and choose **English** or **中文**. Enter your API key and save. You can switch languages and try **Example** before adding a key.
4. Switch your game to windowed or borderless mode, then start selecting text.

The default model is **GPT-6 Luna** (`gpt-6-luna`). You can change the model and API address, including an OpenAI-compatible local vision server. No separate OCR installation is required. API usage may incur charges; local models must be installed separately.

## Data and controls

Only the selected crop—or text you explicitly submit—is sent to your configured model service. Screenshots are not saved automatically. Saved API keys use Windows user encryption and stay in local app settings. Vocabulary is saved only when you choose to collect it.

**Esc** cancels selection or hides the panel. Closing the panel keeps the app available; right-click **あ** or the tray icon and select **Exit** to quit completely. Do this before launching an updated copy.

## Build and troubleshooting

Optionally run **`build_exe.bat`** on Windows, then open `dist\KanaLens\KanaLens.exe`. Keep the whole `dist\KanaLens` folder together.

Use **`start_debug.bat`** for startup errors. If capture is black, try windowed or borderless mode. Small text, stylized fonts, and names can be misread; select more context or correct the text manually.
