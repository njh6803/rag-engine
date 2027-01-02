"""확인용 문서를 out 폴더에 모은다. 실제 업무 문서는 쓰지 않는다."""

import shutil
import sys
from pathlib import Path

import docx

repo = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

laws = repo / "evals" / "public-docs" / "documents" / "laws"
shutil.copyfile(laws / "최저임금법시행령.pdf", out / "최저임금법시행령.pdf")
shutil.copyfile(laws / "최저임금법.hwpx", out / "최저임금법.hwpx")

document = docx.Document()
document.add_heading("도서 대출 규정 (확인용 견본)", level=1)
document.add_heading("제1조 대출 기간", level=2)
document.add_paragraph("자료실의 도서는 한 사람이 한 번에 다섯 권까지, 14일 동안 빌릴 수 있다.")
document.add_heading("제2조 연체", level=2)
document.add_paragraph("반납일을 넘긴 사람은 연체한 날수만큼 새 대출을 할 수 없다.")
document.save(str(out / "도서대출규정-견본.docx"))

for path in sorted(out.iterdir()):
    print(path.name, path.stat().st_size)
