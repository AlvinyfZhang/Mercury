#!/usr/bin/env python3
"""Deliver finished PDFs to the self-contained macOS OCR app, without blocking downloads."""
import argparse
import os
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

APP = Path(__file__).resolve().parent / 'Mercury.app'


def launch(paths, background=True):
    if os.environ.get('MERCURY_INSIDE')=='1':
        print('@Mercury@'+json.dumps({'ready':[str(p.resolve()) for p in paths]},ensure_ascii=False),flush=True)
        return
    args = ['/usr/bin/open']
    if background:
        args.append('-g')
    args.extend(['-a', str(APP)])
    subprocess.run(args + [str(p.resolve()) for p in paths], check=True, timeout=30)


class OCRDispatcher:
    """The crawler calls ready only after validating and committing a complete file."""
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.pending = queue.Queue()
        self.worker = None
        self.sent = self.failed = 0
        self.index = {}

    def __enter__(self):
        if self.enabled:
            self.worker = threading.Thread(target=self._deliver, daemon=True)
            self.worker.start()
        return self

    def ready(self, path, sha256):
        if self.enabled and path.suffix.lower() == '.pdf':
            self.pending.put((path, sha256))

    def __exit__(self, *_):
        if self.worker:
            self.pending.put(None)
            self.worker.join()
            print(f'OCR 已提交 {self.sent} 份，提交失败 {self.failed} 份。识别进度和质检请看「Mercury OCR」。')

    def _processed(self, path, sha256):
        # Group reports by source name. Do not copy any extracted text into the crawler index.
        folder = path.parent / 'Mercury OCR'
        if folder not in self.index:
            saved = self.index[folder] = set()
            for report in folder.glob('*/质检.json'):
                try:
                    data = json.loads(report.read_text('utf-8'))
                    if data.get('version',0)>=4 and all((report.parent / f).is_file() for f in ('正文.txt','文字排版.pdf','原版可检索.pdf','版面.html')):
                        saved.add((data['source'], data['sourceSHA256']))
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        return (path.name, sha256) in self.index[folder]

    def _deliver(self):
        done = False
        while not done:
            item = self.pending.get()
            batch = []
            while True:
                if item is None:
                    done = True
                    break
                path, digest = item
                if os.environ.get('MERCURY_INSIDE')=='1' or not self._processed(path, digest):
                    batch.append(path)
                if len(batch) >= 32:
                    break
                try:
                    item = self.pending.get(timeout=0.18)
                except queue.Empty:
                    break
            if batch:
                try:
                    launch(batch)
                    self.sent += len(batch)
                except (OSError, subprocess.SubprocessError) as e:
                    self.failed += len(batch)
                    print('未能启动 OCR，下载文件已保留，可直接在Mercury OCR 里打开附件文件夹。', e, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description='在Mercury OCR 中打开 PDF 或目录，已识别文件直接载入结果。')
    parser.add_argument('paths', type=Path, nargs='*', default=[APP.parent/'条约数据'/'附件'])
    args = parser.parse_args()
    launch(args.paths, background=False)


if __name__ == '__main__':
    main()
