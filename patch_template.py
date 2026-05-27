import sys
sys.stdout.reconfigure(encoding="utf-8")

with open("F:\\CASE1.6\\templates\\incident_detail.html", "r", encoding="utf-8") as f:
    content = f.read()

changes = 0

# 1. Replace dispatch section - add 事故队 group buttons
old_dispatch = '''dispatch-unit-panels">
              {% for unit_name, unit_officers in all_officers_by_unit.items() if not unit_name.startswith('\\u4e8b\\u6545\\u961f-') and unit_name not in ('\\u5f85\\u5b9a') %}
              <div class="mb-2">
                <div class="small fw-bold text-muted mb-1">{{ unit_name }}</div>
                <div class="d-flex flex-wrap gap-1 mb-1">
                  {% for o in unit_officers if o.role=='officer' %}
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                  {% for o in unit_officers if o.role=='dispatcher' %}
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                </div>
                <div class="d-flex flex-wrap gap-1">
                  {% for o in unit_officers if o.role=='clerk' %}
                  <button type="button" class="btn btn-sm btn-outline-secondary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                </div>
              </div>
              {% endfor %}
            </div>'''

new_dispatch = '''dispatch-unit-panels">
              {# 事故队直接显示三组至九组办案组，不显示民警 #}
              <div class="mb-2">
                <div class="small fw-bold text-muted mb-1">事故队</div>
                <div class="d-flex flex-wrap gap-1">
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-三组" onclick="selectGroupDispatch(this)">三组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-四组" onclick="selectGroupDispatch(this)">四组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-五组" onclick="selectGroupDispatch(this)">五组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-六组" onclick="selectGroupDispatch(this)">六组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-七组" onclick="selectGroupDispatch(this)">七组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-八组" onclick="selectGroupDispatch(this)">八组</button>
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-unit="事故队-九组" onclick="selectGroupDispatch(this)">九组</button>
                </div>
              </div>
              {% for unit_name, unit_officers in all_officers_by_unit.items() if not unit_name.startswith('\\u4e8b\\u6545') and unit_name not in ('\\u5f85\\u5b9a') %}
              <div class="mb-2">
                <div class="small fw-bold text-muted mb-1">{{ unit_name }}</div>
                <div class="d-flex flex-wrap gap-1 mb-1">
                  {% for o in unit_officers if o.role=='officer' %}
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                  {% for o in unit_officers if o.role=='dispatcher' %}
                  <button type="button" class="btn btn-sm btn-outline-primary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                </div>
                <div class="d-flex flex-wrap gap-1">
                  {% for o in unit_officers if o.role=='clerk' %}
                  <button type="button" class="btn btn-sm btn-outline-secondary officer-btn-dispatch"
                    data-id="{{ o.id }}" data-unit="{{ unit_name }}" onclick="selectOfficerDispatch(this)">{{ o.username }}</button>
                  {% endfor %}
                </div>
              </div>
              {% endfor %}
            </div>'''

if old_dispatch in content:
    content = content.replace(old_dispatch, new_dispatch, 1)
    changes += 1
    print("OK: Dispatch section patched")
else:
    print("ERROR: Dispatch section pattern not found")

# 2. Replace reassign dropdown
old_reassign = '''              <option value="事故队1">事故队1（周艳）</option>
              <option value="事故队2">事故队2（李芳）</option>'''

new_reassign = '''              <option value="事故队-三组">事故队-三组</option>
              <option value="事故队-四组">事故队-四组</option>
              <option value="事故队-五组">事故队-五组</option>
              <option value="事故队-六组">事故队-六组</option>
              <option value="事故队-七组">事故队-七组</option>
              <option value="事故队-八组">事故队-八组</option>
              <option value="事故队-九组">事故队-九组</option>'''

if old_reassign in content:
    content = content.replace(old_reassign, new_reassign, 1)
    changes += 1
    print("OK: Reassign dropdown patched")
else:
    print("WARNING: Reassign dropdown pattern not found")

# 3. Add selectGroupDispatch JS function
old_js = """    function selectOfficerDispatch(btn) {
      document.querySelectorAll('.officer-btn-dispatch.active').forEach(function(b) { b.classList.remove('active'); });
      btn.classList.add('active');
      document.getElementById('dispatch-officer-id').value = btn.getAttribute('data-id');
      document.getElementById('dispatch-unit-hidden').value = btn.getAttribute('data-unit');
      var submitBtn = document.getElementById('dispatch-submit-btn');
      submitBtn.disabled = false;
      submitBtn.textContent = '\U0001f4e4 \u786e\u8ba4\u6d3e\u53d1\u81f3 ' + btn.getAttribute('data-unit') + ' - ' + btn.textContent;
    }"""

new_js = """    function selectOfficerDispatch(btn) {
      document.querySelectorAll('.officer-btn-dispatch.active').forEach(function(b) { b.classList.remove('active'); });
      btn.classList.add('active');
      document.getElementById('dispatch-officer-id').value = btn.getAttribute('data-id');
      document.getElementById('dispatch-unit-hidden').value = btn.getAttribute('data-unit');
      var submitBtn = document.getElementById('dispatch-submit-btn');
      submitBtn.disabled = false;
      submitBtn.textContent = '\U0001f4e4 \u786e\u8ba4\u6d3e\u53d1\u81f3 ' + btn.getAttribute('data-unit') + ' - ' + btn.textContent;
    }
    function selectGroupDispatch(btn) {
      document.querySelectorAll('.officer-btn-dispatch.active').forEach(function(b) { b.classList.remove('active'); });
      btn.classList.add('active');
      document.getElementById('dispatch-officer-id').value = '';
      document.getElementById('dispatch-unit-hidden').value = btn.getAttribute('data-unit');
      var submitBtn = document.getElementById('dispatch-submit-btn');
      submitBtn.disabled = false;
      submitBtn.textContent = '\U0001f4e4 \u786e\u8ba4\u6d3e\u53d1\u7ed9 ' + btn.textContent;
    }"""

if old_js in content:
    content = content.replace(old_js, new_js, 1)
    changes += 1
    print("OK: JS function patched")
else:
    print("ERROR: JS function pattern not found")

# 4. Remove required from officer_id hidden
old_hid = '<input type="hidden" id="dispatch-officer-id" name="officer_id" required>'
new_hid = '<input type="hidden" id="dispatch-officer-id" name="officer_id">'
if old_hid in content:
    content = content.replace(old_hid, new_hid, 1)
    changes += 1
    print("OK: Removed required from officer_id")
else:
    print("WARNING: Hidden field pattern not found")

with open("F:\\CASE1.6\\templates\\incident_detail.html", "w", encoding="utf-8") as f:
    f.write(content)
print(f"ALL CHANGES SAVED ({changes} changes)")
