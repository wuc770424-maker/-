with open('case_bp.py', 'r', encoding='utf-8') as f:
    content = f.read()
idx = content.find('def edit_case')
if idx >= 0:
    end = content.find('\n@', idx)
    print(content[idx:end])
