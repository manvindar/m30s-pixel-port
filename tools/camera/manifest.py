from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

with ZipFile("manifest.apk") as z:
    Path("AndroidManifest.xml").write_bytes(z.read("AndroidManifest.xml"))
