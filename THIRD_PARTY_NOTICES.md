# Third-party notices

Wingover is licensed under Apache-2.0. It depends on the third-party packages below (runtime and optional extras),
pinned in `uv.lock`. Licence data comes from each package's metadata (generated with `uv export` + `importlib.metadata`).
Each package's full licence text ships with the package.

Notes:

* **PySide6 / Qt** are used under the LGPL-3.0 as dynamically linked libraries. Binary distributions must include the
  Qt licence texts, keep Qt replaceable and offer the corresponding Qt source (see https://www.qt.io/licensing/).
* **Silero VAD** model (MIT, snakers4/silero-vad) is downloaded at setup time by `scripts/fetch_models.py` and verified by SHA256.
* **Whisper models** for faster-whisper (MIT, OpenAI weights converted by Systran) are downloaded on first use.
* **Freefall** (MIT, Copyright (c) 2026 Freefall contributors): design ideas are credited in docs; any adapted code carries
  an attribution comment and the MIT permission notice below.

Packages pulled in only on other platforms or Python versions (not installed on Windows / Python 3.12) are omitted: backports-tarfile, httpx2-jsfetch, importlib-metadata, jeepney, lazy-importer, secretstorage, zipp.

| Package | Version | Licence | Project |
|---|---|---|---|
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| anyio | 4.16.0 | MIT | https://github.com/agronholm/anyio |
| attrs | 26.1.0 | MIT |  |
| av | 18.1.1 | BSD-3-Clause | https://github.com/PyAV-Org/PyAV |
| av | 19.1.0 | BSD-3-Clause | https://github.com/PyAV-Org/PyAV |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | https://github.com/certifi/python-certifi |
| cffi | 2.1.1 | MIT-0 | https://github.com/python-cffi/cffi |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click/ |
| colorama | 0.4.6 | BSD License | https://github.com/tartley/colorama |
| comtypes | 1.5.0 | MIT | https://github.com/enthought/comtypes |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| ctranslate2 | 4.9.3 | MIT | https://opennmt.net |
| faster-whisper | 1.2.1 | MIT License | https://github.com/SYSTRAN/faster-whisper |
| filelock | 4.6.1 | MIT | https://github.com/tox-dev/filelock |
| flatbuffers | 26.12.11 | Apache 2.0 | https://google.github.io/flatbuffers/ |
| fsspec | 2026.9.0 | BSD-3-Clause | https://github.com/fsspec/filesystem_spec |
| h11 | 0.16.0 | MIT License | https://github.com/python-hyper/h11 |
| hf-xet | 1.8.2 | Apache-2.0 | https://github.com/huggingface/xet-core |
| httpcore | 1.0.9 | BSD-3-Clause | https://www.encode.io/httpcore/ |
| httpcore2 | 2.18.1 | BSD-3-Clause | https://github.com/pydantic/httpx2 |
| httpx | 0.29.0 | BSD-3-Clause | https://github.com/encode/httpx |
| httpx2 | 2.18.1 | BSD-3-Clause | https://github.com/pydantic/httpx2 |
| huggingface-hub | 2.7.0 | Apache Software License | https://github.com/huggingface/huggingface_hub |
| idna | 3.22 | BSD-3-Clause | https://github.com/kjd/idna |
| jaraco-classes | 3.4.0 | MIT License | https://github.com/jaraco/jaraco.classes |
| jaraco-context | 6.1.2 | MIT | https://github.com/jaraco/jaraco.context |
| jaraco-functools | 4.6.0 | MIT | https://github.com/jaraco/jaraco.functools |
| jsonschema | 4.26.0 | MIT | https://github.com/python-jsonschema/jsonschema |
| jsonschema-specifications | 2025.9.1 | MIT | https://github.com/python-jsonschema/jsonschema-specifications |
| keyring | 25.7.0 | MIT | https://github.com/jaraco/keyring |
| mcp | 2.3.0 | MIT License | https://modelcontextprotocol.io |
| mcp-types | 2.3.0 | MIT License | https://modelcontextprotocol.io |
| more-itertools | 11.2.1 | MIT | https://github.com/more-itertools/more-itertools |
| mss | 10.2.0 | MIT License | https://github.com/BoboTiG/python-mss |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://numpy.org |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://numpy.org |
| onnxruntime | 1.32.0 | MIT License | https://onnxruntime.ai |
| opentelemetry-api | 1.46.1 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | https://github.com/pypa/packaging |
| pillow | 13.0.0 | MIT-CMU | https://python-pillow.org |
| protobuf | 7.37.0 | BSD-3-Clause | https://developers.google.com/protocol-buffers/ |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic-core | 2.50.5 | MIT | https://github.com/pydantic/pydantic |
| pyjwt | 2.15.1 | MIT | https://github.com/jpadilla/pyjwt |
| pyside6-essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | https://pyside.org |
| python-multipart | 0.0.34 | Apache-2.0 | https://github.com/Kludex/python-multipart |
| pywin32 | 312 | Python Software Foundation License | https://github.com/mhammond/pywin32 |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause | https://github.com/enthought/pywin32-ctypes |
| pyyaml | 6.0.5 | MIT License | https://pyyaml.org/ |
| referencing | 0.37.0 | MIT | https://github.com/python-jsonschema/referencing |
| rpds-py | 2026.9.1 | MIT | https://github.com/crate-py/rpds |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | https://pyside.org |
| sounddevice | 0.5.6 | MIT | https://github.com/spatialaudio/python-sounddevice/ |
| sse-starlette | 4.0.1 | BSD-3-Clause | https://github.com/sysid/sse-starlette |
| starlette | 1.10.0 | BSD-3-Clause | https://github.com/Kludex/starlette |
| tokenizers | 0.23.3 | Apache Software License | https://github.com/huggingface/tokenizers |
| tomli-w | 1.2.0 | MIT License | https://github.com/hukkin/tomli-w |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | https://tqdm.github.io |
| truststore | 0.10.5 | MIT | https://github.com/sethmlarson/truststore |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection |
| uvicorn | 0.57.0 | BSD-3-Clause | https://uvicorn.dev/ |
| websockets | 17.4 | BSD-3-Clause | https://github.com/python-websockets/websockets |
| winrt-runtime | 4.2.1 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-foundation | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-foundation-collections | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-globalization | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-graphics-imaging | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-media-ocr | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-media-speechsynthesis | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |
| winrt-windows-storage-streams | 4!10.0.28000.3231 | MIT | https://github.com/pywinrt/pywinrt |

## MIT licence notice for code adapted from Freefall

Copyright (c) 2026 Freefall contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
