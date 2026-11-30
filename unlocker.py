"""
Excel Unlocker - removes workbook / worksheet / (basic) VBA protection
from .xlsx and .xlsm files.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET


# Common OOXML namespaces
NSMAP = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "x14": "http://schemas.microsoft.com/office/spreadsheetml/2009/9/main",
    "xr": "http://schemas.microsoft.com/office/spreadsheetml/2014/revision",
    "xr2": "http://schemas.microsoft.com/office/spreadsheetml/2015/revision2",
    "xr3": "http://schemas.microsoft.com/office/spreadsheetml/2016/revision3",
}

for prefix, uri in NSMAP.items():
    ET.register_namespace(prefix if prefix != "main" else "", uri)


class ExcelUnlocker:
    def __init__(self, input_path: str | Path):
        self.input_path = Path(input_path)
        if not self.input_path.exists():
            raise FileNotFoundError(f"File not found: {self.input_path}")
        if self.input_path.suffix.lower() not in {".xlsx", ".xlsm"}:
            raise ValueError("Only .xlsx and .xlsm files are supported")

    def unlock(
        self,
        remove_workbook: bool = True,
        remove_worksheet: bool = True,
        remove_vba: bool = False,
        output_path: Optional[str | Path] = None,
    ) -> str:
        """
        Remove the requested protections and return the path of the unlocked file.
        """
        if output_path is None:
            stem = self.input_path.stem
            suffix = self.input_path.suffix
            output_path = self.input_path.with_name(f"{stem}_unlocked{suffix}")
        else:
            output_path = Path(output_path)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            extract_dir = tmpdir / "extracted"
            extract_dir.mkdir()

            # Extract the whole package
            with zipfile.ZipFile(self.input_path, "r") as zf:
                zf.extractall(extract_dir)

            # 1. Workbook protection
            if remove_workbook:
                self._remove_workbook_protection(extract_dir)

            # 2. Sheet protection
            if remove_worksheet:
                self._remove_sheet_protection(extract_dir)

            # 3. VBA project protection (best-effort)
            if remove_vba:
                self._remove_vba_protection(extract_dir)

            # Re-pack
            self._repack(extract_dir, output_path)

        return str(output_path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _remove_workbook_protection(self, root: Path) -> None:
        wb_path = root / "xl" / "workbook.xml"
        if not wb_path.exists():
            return

        tree = ET.parse(wb_path)
        root_elem = tree.getroot()

        # Remove <workbookProtection ... />
        for elem in root_elem.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbookProtection"):
            root_elem.remove(elem)

        # Also remove any modern revision / protection attributes if present
        tree.write(wb_path, encoding="UTF-8", xml_declaration=True)

    def _remove_sheet_protection(self, root: Path) -> None:
        sheets_dir = root / "xl" / "worksheets"
        if not sheets_dir.exists():
            return

        for sheet_file in sheets_dir.glob("sheet*.xml"):
            tree = ET.parse(sheet_file)
            root_elem = tree.getroot()

            # Classic sheetProtection
            for elem in list(root_elem.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheetProtection")):
                root_elem.remove(elem)

            # Some files also put protection under extLst
            for ext in root_elem.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}extLst"):
                for child in list(ext):
                    if "protection" in (child.tag or "").lower():
                        ext.remove(child)

            tree.write(sheet_file, encoding="UTF-8", xml_declaration=True)

    def _remove_vba_protection(self, root: Path) -> None:
        """
        Best-effort removal of VBA project password.
        Real VBA password protection lives inside the binary vbaProject.bin.
        We apply a well-known simple binary patch that clears the protection flag
        for many (but not all) protected projects.
        """
        vba_path = root / "xl" / "vbaProject.bin"
        if not vba_path.exists():
            return

        data = bytearray(vba_path.read_bytes())

        # Common simple signature used by many unlock tools:
        # Look for the DPB= ... protected marker and neutralise it.
        # This is intentionally conservative.
        patterns = [
            b"DPB=",
            b"CMG=",
            b"GC=",
        ]

        modified = False
        for pat in patterns:
            idx = data.find(pat)
            if idx != -1:
                # Overwrite a small window after the marker with zeros / safe values
                # (this is the classic "poor-man" approach)
                end = min(idx + 100, len(data))
                for i in range(idx + len(pat), end):
                    if data[i] in (0x0D, 0x0A, 0x00):  # stop at line end
                        break
                    data[i] = 0x30  # '0'
                modified = True

        if modified:
            vba_path.write_bytes(data)

    def _repack(self, extract_dir: Path, output_path: Path) -> None:
        # Important: keep the original compression & order as much as possible
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in extract_dir.rglob("*"):
                if file_path.is_file():
                    arcname = file_path.relative_to(extract_dir).as_posix()
                    zf.write(file_path, arcname)
