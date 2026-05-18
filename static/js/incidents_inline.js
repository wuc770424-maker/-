/* incidents_inline.js — 接警单列表内联接警录入脚本 */

/* ===== 展开/折叠录入表单 ===== */
function toggleIncidentForm() {
  var form = document.getElementById('inline-incident-form');
  var btn  = document.getElementById('btn-toggle-form');
  if (form.style.display === 'none') {
    form.style.display = 'block';
    btn.textContent = '✕ 收起';
    btn.classList.replace('btn-danger', 'btn-outline-danger');
    // 初始化接警时间为当前时间
    var now = new Date();
    var pad = function(n) { return String(n).padStart(2, '0'); };
    document.getElementById('inline-received-at').value =
      now.getFullYear() + '-' + pad(now.getMonth()+1) + '-' + pad(now.getDate()) +
      'T' + pad(now.getHours()) + ':' + pad(now.getMinutes());
    document.getElementById('location-street').focus();
  } else {
    form.style.display = 'none';
    btn.textContent = '＋ 接警录入';
    btn.classList.replace('btn-outline-danger', 'btn-danger');
  }
}

/* ===== 江汉区街道 → 管辖中队映射表 ===== */
// STREET_UNIT_MAP 从 road_unit_map.js 加载


function matchUnit(streetText) {
  if (!streetText) return null;
  var keys = Object.keys(STREET_UNIT_MAP);
  for (var i = 0; i < keys.length; i++) {
    if (streetText.indexOf(keys[i]) !== -1) {
      return { keyword: keys[i], unit: STREET_UNIT_MAP[keys[i]] };
    }
  }
  return null;
}

var streetInput   = null;
var unitHint      = null;
var locationFull  = null;
var suggestedUnit = null;
var dupResult     = null;
var callerInfo    = null;
var plateNo       = null;

function bindElements() {
  streetInput   = document.getElementById('location-street');
  unitHint      = document.getElementById('unit-hint');
  locationFull  = document.getElementById('location-full');
  suggestedUnit = document.getElementById('suggested-unit');
  dupResult     = document.getElementById('dup-result');
  callerInfo    = document.getElementById('caller-info');
  plateNo       = document.getElementById('plate-no');
}

function updateUnitHint() {
  if (!streetInput) return;
  var street = streetInput.value.trim();
  var match  = matchUnit(street);
  if (locationFull) locationFull.value = street ? '武汉市江汉区' + street : '';
  if (suggestedUnit) suggestedUnit.value = match ? match.unit : '';
  if (!unitHint) return;
  if (!street) {
    unitHint.innerHTML = '<span class="text-muted small">请输入路段/街道名称，系统将自动匹配所属辖区管理中队供参考</span>';
    return;
  }
  if (match) {
    unitHint.innerHTML =
      '<span class="badge bg-primary px-3 py-2">' +
      '<i class="bi bi-info-circle me-1"></i>建议辖区中队：' + match.unit +
      '　<span class="small fw-normal">（依据：' + match.keyword + '，供指挥人员参考）</span>' +
      '</span>';
  } else {
    unitHint.innerHTML =
      '<span class="badge bg-secondary px-3 py-2">' +
      '<i class="bi bi-question-circle me-1"></i>未匹配到辖区中队，请派发时手动选择' +
      '</span>';
  }
}

/* ===== 查重逻辑 ===== */
var dupCheckTimer = null;
var TYPE_MAP = {
  'collision':'碰撞事故','property_damage':'财产损失事故','injury':'伤人事故',
  'fatality':'死亡事故','hit_and_run':'逃逸事故','drunk_driving':'饮酒驾车事故',
  'pedestrian':'行人事故','multi_vehicle':'多车碰撞事故','single_vehicle':'单车事故',
  'ebike':'电动车事故','unknown':'未知类型'
};
var STATUS_MAP = {
  'pending':'待派发','unit_assigned':'已派单位','dispatched':'已派发',
  'accepted':'已接单','case_created':'已建案'
};

function doDuplicateCheck() {
  if (!streetInput) return;
  var street  = streetInput.value.trim();
  var plate   = plateNo ? plateNo.value.trim() : '';
  var caller  = callerInfo ? callerInfo.value.trim() : '';
  var recvAt = document.getElementById('inline-received-at')
    ? document.getElementById('inline-received-at').value : '';
  if (!street && !plate && !caller) { if (dupResult) dupResult.style.display = 'none'; return; }
  var params = new URLSearchParams({ street: street, received_at: recvAt, caller_info: caller, plate: plate });
  if (dupResult) {
    dupResult.innerHTML = '<div class="text-muted small"><i class="bi bi-hourglass-split me-1"></i>正在查询疑似重复警情...</div>';
    dupResult.style.display = 'block';
  }
  fetch('/api/check_incident_duplicate?' + params.toString())
    .then(function(r) { return r.json(); })
    .then(function(res) {
      if (!dupResult) return;
      if (res.code !== 200) {
        dupResult.innerHTML = '<div class="alert alert-secondary py-2 small mb-0">' + res.message + '</div>';
        return;
      }
      var matches = res.data && res.data.matches ? res.data.matches : [];
      if (matches.length === 0) {
        dupResult.innerHTML = '<div class="alert alert-success py-2 small mb-0"><i class="bi bi-check-circle me-1"></i>未发现重复警情，可以继续录入</div>';
        return;
      }
      var html = '<div class="alert alert-danger py-2 small mb-0"><i class="bi bi-exclamation-triangle me-1"></i><strong>发现 ' + matches.length + ' 条疑似重复警情，请核实：</strong><div class="list-group list-group-flush mt-2">';
      for (var i = 0; i < matches.length; i++) {
        var m = matches[i];
        var typeLabel   = TYPE_MAP[m.incident_type] || m.incident_type || '—';
        var statusLabel = STATUS_MAP[m.status] || m.status || '—';
        var reasonColor = m.match_reason && m.match_reason.indexOf('号牌') !== -1 ? 'text-danger' : 'text-primary';
        var badgeClass = m.status === 'pending' ? 'warning text-dark' : (m.status === 'unit_assigned' ? 'primary' : (m.status === 'dispatched' ? 'info' : 'secondary'));
        html += '<div class="list-group-item px-2 py-2"><div class="d-flex justify-content-between align-items-start"><div><a href="/incident/' + m.id + '" target="_blank" class="fw-bold text-decoration-none">' + m.incident_number + '</a> <span class="badge bg-' + badgeClass + ' ms-1">' + statusLabel + '</span></div><span class="badge bg-light text-dark small">' + (m.received_at || '') + '</span></div><div class="small mt-1"><i class="bi bi-geo-alt me-1"></i>' + (m.location || '') + '</div><div class="small mt-1"><span class="badge bg-light text-dark me-1">' + typeLabel + '</span><span class="' + reasonColor + ' fw-semibold"><i class="bi bi-link-45deg me-1"></i>' + (m.match_reason || '') + '</span></div>' + (m.assigned_unit ? '<div class="small mt-1 text-muted">处理单位：' + m.assigned_unit + '</div>' : '') + '<div class="mt-1"><button type="button" class="btn btn-sm btn-outline-danger" onclick="mergeIntoThis(' + m.id + ')"><i class="bi bi-link-45deg me-1"></i>合并到本条</button></div></div>';
      }
      html += '</div></div>';
      dupResult.innerHTML = html;
    })
    .catch(function() {
      if (dupResult) {
        dupResult.innerHTML = '<div class="alert alert-secondary py-2 small mb-0"><i class="bi bi-wifi me-1"></i>查询失败，请检查网络</div>';
      }
    });
}

function scheduleDupCheck() {
  clearTimeout(dupCheckTimer);
  dupCheckTimer = setTimeout(doDuplicateCheck, 800);
}

/* ===== 合并功能 ===== */
function mergeIntoThis(targetId) {
  if (!confirm('确认将当前录入的警情合并到该条警情（' + targetId + '）？')) return;
  var form = document.getElementById('incident-form');
  var fd = new FormData(form);
  fd.append('merge_target', targetId);
  fetch('/api/merge_incidents', {
    method: 'POST',
    body: new URLSearchParams(fd)
  })
    .then(function(r) { return r.json(); })
    .then(function(res) {
      if (res.code === 200) {
        alert('合并成功！');
        window.location.reload();
      } else {
        alert('合并失败：' + (res.message || '未知错误'));
      }
    })
    .catch(function() { alert('请求失败，请检查网络'); });
}

/* ===== 初始化 ===== */
document.addEventListener('DOMContentLoaded', function() {
  bindElements();
  if (streetInput) {
    streetInput.addEventListener('input', function() {
      updateUnitHint();
      scheduleDupCheck();
    });
  }
  if (callerInfo) callerInfo.addEventListener('input', scheduleDupCheck);
  if (plateNo)      plateNo.addEventListener('input',      scheduleDupCheck);
  var recvAtEl = document.getElementById('inline-received-at');
  if (recvAtEl) recvAtEl.addEventListener('change', scheduleDupCheck);
  var btnCheck = document.getElementById('btn-check-dup');
  if (btnCheck) btnCheck.addEventListener('click', doDuplicateCheck);
  var form = document.getElementById('incident-form');
  if (form) {
    form.addEventListener('submit', function(e) {
      if (!streetInput) return;
      var street = streetInput.value.trim();
      if (!street) {
        e.preventDefault();
        streetInput.classList.add('is-invalid');
        streetInput.focus();
        return;
      }
      if (locationFull) locationFull.value = '武汉市江汉区' + street;
      streetInput.classList.remove('is-invalid');
    });
  }
  // 如果 URL 带 ?form=open 参数，自动展开表单
  if (new URLSearchParams(window.location.search).get('form') === 'open') {
    toggleIncidentForm();
  }
});
