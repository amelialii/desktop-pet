# Third-party software in Frog.app

Their license texts are in `Frog.app/Contents/Resources/licenses/`.

| Software | License | Source |
|---|---|---|
| Qt and PySide6 / Shiboken 6.9.3 | LGPL-3.0 | https://download.qt.io/official_releases/QtForPython/ and https://download.qt.io/archive/qt/6.9/6.9.3/ |
| Python | PSF-2.0 | https://www.python.org/ |
| Pillow (and the image libraries in it) | MIT-CMU and others listed in its license | https://github.com/python-pillow/Pillow |
| NumPy | BSD-3-Clause and others listed in its license | https://github.com/numpy/numpy |
| PyObjC | MIT | https://github.com/ronaldoussoren/pyobjc |
| PyInstaller bootloader | GPL-2.0-or-later with an exception for bundled apps | https://github.com/pyinstaller/pyinstaller |

Qt and PySide6 are separate library files inside the app. You may replace them with your own
compatible builds, then re-sign with `codesign --force --deep --sign - Frog.app`. You can also
rebuild the app from this repository with `packaging/build_mac.sh`, using your own art in `assets/public/`.
