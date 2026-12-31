"""Inspect or replace Office text slots. Requires Python 3.9+ and lxml."""
import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
S = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'


def groups(path, root):
    if re.fullmatch(r'word/(document|header\d+|footer\d+)\.xml', path):
        ns, tag = W, 'p'
    elif re.fullmatch(r'ppt/slides/slide\d+\.xml', path):
        ns, tag = A, 'p'
    elif re.fullmatch(r'xl/(sharedStrings|worksheets/sheet\d+)\.xml', path):
        ns, tag = S, 'si' if 'sharedStrings' in path else 'is'
    else:
        return
    parent = f'{{{ns}}}{tag}'
    for index, block in enumerate(root.iter(parent), 1):
        nodes = [n for n in block.iter(f'{{{ns}}}t')
                 if next(n.iterancestors(parent)) is block
                 and not any(x.tag in (f'{{{S}}}rPh', f'{{{A}}}fld', f'{{{W}}}del')
                             for x in n.iterancestors())]
        if any(n.text for n in nodes):
            yield f'{path}#{index}', nodes


def process(source, changes=None, output=None):
    slots, edits = {}, {}
    with ZipFile(source) as archive:
        for name in archive.namelist():
            if not name.endswith('.xml') or not name.startswith(('word/', 'ppt/slides/', 'xl/')):
                continue
            root = ET.fromstring(archive.read(name), ET.XMLParser(resolve_entities=False, no_network=True))
            dirty = False
            for key, nodes in groups(name, root):
                parts = [n.text or '' for n in nodes]
                slots[key] = parts
                if changes is None or key not in changes:
                    continue
                values = changes[key]
                if isinstance(values, str):
                    values = [values] + [''] * (len(nodes)-1)
                if not isinstance(values, list) or len(values) != len(nodes) or not all(isinstance(v,str) for v in values):
                    raise ValueError(f'{key} 需要字符串或 {len(nodes)} 个文本片段')
                for node, value in zip(nodes, values):
                    node.text = value
                    if value != value.strip():
                        node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                dirty = True
            if dirty:
                edits[name] = ET.tostring(root, encoding='UTF-8', xml_declaration=True)
        if changes is None:
            return slots
        if not changes or changes.keys() - slots.keys():
            raise ValueError(f'映射为空或位置无效 {changes.keys()-slots.keys()}')
        if source.suffix.lower() != output.suffix.lower():
            raise ValueError('输出扩展名必须一致')
        with ZipFile(output, 'x') as dest:
            for entry in archive.infolist():
                data = edits[entry.filename] if entry.filename in edits else archive.read(entry)
                dest.writestr(entry, data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--map', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if bool(args.map) != bool(args.out):
        parser.error('--map 和 --out 必须同时指定')
    if args.map:
        process(args.source, json.loads(args.map.read_text(encoding='utf8')), args.out)
    else:
        print(json.dumps(process(args.source), ensure_ascii=False, indent=2))
