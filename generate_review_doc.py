import os, sys
from pathlib import Path
from docx import Document
from docx.shared import Pt

# Paths
markdown_path = Path(r"C:/Users/aaryp/.gemini/antigravity/brain/1cdbfba0-7f83-4300-8198-77ca14f9dee4/review.md")
output_path = Path(r"C:/Users/aaryp/.gemini/antigravity/brain/1cdbfba0-7f83-4300-8198-77ca14f9dee4/review.docx")

# Read markdown content
with markdown_path.open('r', encoding='utf-8') as f:
    lines = [ln.rstrip('\n') for ln in f]

# Initialize document
doc = Document()

# Title (first line after '#')
title = lines[0].lstrip('# ').strip()
title_para = doc.add_heading(title, level=0)

# Add separator line
doc.add_paragraph('---')

# Team members placeholder (lines 5-10)
team_section_start = lines.index('**Team Members** (to be filled):')
team_members = []
for i in range(team_section_start+2, team_section_start+6):
    member = lines[i].lstrip('- ').strip()
    team_members.append(member)

doc.add_paragraph('Team Members (to be filled):')
for member in team_members:
    doc.add_paragraph(member, style='List Bullet')

doc.add_paragraph('---')

# Project brief starts after line index of '## Project Brief'
brief_start = lines.index('## Project Brief') + 1
brief_lines = []
for ln in lines[brief_start:]:
    if ln.startswith('---'):
        break
    brief_lines.append(ln)

brief_text = '\n'.join(brief_lines).strip('\n')
doc.add_heading('Project Brief', level=1)
for para in brief_text.split('\n\n'):
    doc.add_paragraph(para.strip())

doc.add_paragraph('---')

# Related Research Papers (list)
papers_start = lines.index('## Related Research Papers') + 1
papers = []
for ln in lines[papers_start:]:
    if ln.startswith('---'):
        break
    if ln.strip().startswith('1.'):
        # start new paper
        papers.append(ln.strip())
    elif papers:
        papers[-1] += ' ' + ln.strip()

doc.add_heading('Related Research Papers', level=1)
for paper in papers:
    # remove leading number and dot
    txt = paper.split('. ', 1)[1]
    doc.add_paragraph(txt, style='List Number')

# Footer note
doc.add_paragraph('*Prepared for the BLDC Motor Acoustic Analysis Project*')

# Save
output_path.parent.mkdir(parents=True, exist_ok=True)
doc.save(output_path)
print(f'Document created at {output_path}')
