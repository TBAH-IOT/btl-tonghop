'use strict';
const $ = id => document.getElementById(id);
let key = null;
let glyphVersion = -1;
let mappingDrawn = false;
let streamStarted = false;

const WRITE_STATES = {READY: 'SẴN SÀNG', DRAWING: 'ĐANG GHI NÉT', PEN_UP: 'NHẤC BÚT', REVIEW: 'ĐÃ NHẬN DẠNG'};
const FACE_MODES = {off: 'tắt (chế độ thử)', passive: 'tự động (danh tính + chống giả mạo)', challenge: 'có thử thách quay đầu'};
const ACTIONS = {forward: 'Quay thuận', reverse: 'Quay ngược', speed_up: 'Tăng tốc', speed_down: 'Giảm tốc'};
const REJECT = {unknown_class: 'không thuộc S/G/R/T', low_score: 'điểm tin cậy thấp', close_scores: 'hai chữ quá sát điểm',
  novelty_rejected: 'hình lạ, bị từ chối', quality_rejected: 'nét quá ngắn hoặc quá nhỏ'};
const SPI_REASON = {context_unavailable: 'mất quyền điều khiển lúc gửi', context_changed: 'người điều khiển đã đổi',
  model_rejected: 'model từ chối', quality_rejected: 'nét không đạt', fault_latched: 'bộ phát đang lỗi'};

function setClass(element, name) { element.className = element.className.split(' ').filter(c => !['ok', 'wait', 'bad'].includes(c)).concat(name ? [name] : []).join(' ').trim(); }
function rail(step, status, text) {
  const item = document.querySelector(`#rail li[data-step="${step}"]`);
  setClass(item, status);
  item.querySelector('span').textContent = text;
}
function chip(id, status, text) { const e = $(id); setClass(e, status); e.textContent = text; }

function drawMapping(spi) {
  const body = document.querySelector('#mapping tbody');
  body.replaceChildren();
  for (const [letter, row] of Object.entries(spi.mapping)) {
    const tr = document.createElement('tr');
    tr.dataset.letter = letter;
    const hex = row.hex.toUpperCase();
    for (const text of [letter, ACTIONS[row.action] || row.action, `0x${hex.slice(0, 2)} 0x${hex.slice(2)}`]) {
      const td = document.createElement('td'); td.textContent = text; tr.appendChild(td);
    }
    body.appendChild(tr);
  }
  mappingDrawn = true;
}

function render(s) {
  key = s.key;
  const banner = $('banner');
  if (s.error) { banner.hidden = false; banner.className = 'banner bad'; banner.textContent = `Camera/bộ xử lý đã dừng: ${s.error}`; }
  else if (s.ready && s.face_mode === 'off') { banner.hidden = false; banner.className = 'banner'; banner.textContent = 'CHẾ ĐỘ THỬ: không xác thực khuôn mặt, người to nhất trong khung được chọn. SPI chỉ mô phỏng.'; }
  else if (s.ready && s.face_error) { banner.hidden = false; banner.className = 'banner bad'; banner.textContent = `Lỗi khối khuôn mặt: ${s.face_error}`; }
  else banner.hidden = true;
  if (!s.ready) { $('hint').textContent = s.message || 'Đang khởi động…'; return; }
  if (!streamStarted) { $('stream').src = '/stream.mjpg'; streamStarted = true; }

  chip('chipFace', s.face_mode === 'off' ? 'wait' : 'ok', `Xác thực: ${FACE_MODES[s.face_mode]}`);
  chip('chipSpi', s.spi.physical_output ? 'bad' : '', s.spi.physical_output ? 'SPI: PHÁT THẬT' : 'SPI: mô phỏng');
  chip('chipFps', '', s.fps ? `${s.fps.toFixed(1)} FPS · ${Math.round(s.processing_ms)} ms/frame` : '… FPS');

  const c = s.controller;
  if (s.face_mode === 'off') rail('face', 'wait', 'Bỏ qua (chế độ thử)');
  else if (c.status !== 'none') rail('face', 'ok', `TRUE · ${c.identity}`);
  else if (s.faces.some(f => f.label === 'SPOOF')) rail('face', 'bad', 'Phát hiện giả mạo');
  else if (s.faces.some(f => f.label === 'FALSE')) rail('face', 'bad', 'Không phải thành viên');
  else if (s.faces.length) rail('face', 'wait', s.faces[0].prompt ? `Thử thách: ${s.faces[0].prompt} ${s.faces[0].step}` : 'Đang xác thực…');
  else rail('face', '', 'Chưa thấy khuôn mặt');

  const count = s.people.length;
  if (c.status === 'granted') rail('person', 'ok', `Đã khoá 1/${count} người`);
  else if (c.status === 'grace') rail('person', 'wait', 'Tạm mất khung người');
  else rail('person', count ? 'wait' : '', count ? `${count} người, chưa ai được quyền` : 'Chưa thấy người');

  if (s.hand.verified) rail('hand', 'ok', `Cử chỉ: ${s.hand.gesture}`);
  else rail('hand', c.status === 'granted' ? 'wait' : '', s.hand.reason_vi);

  const w = s.writing;
  const stateBox = $('writeState');
  stateBox.textContent = WRITE_STATES[w.state] || w.state;
  stateBox.className = 'state' + (w.state === 'DRAWING' ? ' drawing' : w.state === 'REVIEW' ? ' review' : '');
  $('hint').textContent = c.status === 'none' ? c.reason_vi : (!s.hand.verified && w.state === 'READY' ? s.hand.reason_vi : w.hint);
  $('progress').style.width = `${Math.round((w.progress || 0) * 100)}%`;
  if (w.state === 'DRAWING' || w.state === 'PEN_UP') rail('letter', 'wait', `Đang viết · ${w.points} điểm`);
  else if (w.state === 'REVIEW' && s.result) rail('letter', s.result.accepted ? 'ok' : 'bad', s.result.accepted ? `Chữ ${s.result.label}` : 'Bị từ chối');
  else rail('letter', '', 'Chờ nét viết');

  if (w.glyph_version !== glyphVersion) { glyphVersion = w.glyph_version; $('glyph').src = `/api/glyph.png?v=${glyphVersion}`; }

  const r = s.result;
  const letter = $('letter');
  if (!r) { letter.textContent = '–'; setClass(letter, ''); }
  else {
    letter.textContent = r.accepted ? r.label : '?';
    setClass(letter, r.accepted ? 'ok' : 'bad');
    letter.classList.toggle('stale', w.state === 'DRAWING' || w.state === 'PEN_UP');
    const score = r.score == null ? '' : ` · điểm ${(r.score * 100).toFixed(1)}%`;
    $('resultDetail').textContent = r.accepted
      ? `Chấp nhận chữ ${r.label}${score}.`
      : `Từ chối${r.label ? ` (gần nhất: ${r.label})` : ''}${score} — ${REJECT[r.rejection_reason] || r.rejection_reason || 'không rõ'}.`;
  }

  if (!mappingDrawn) drawMapping(s.spi);
  $('spiMode').textContent = s.spi.physical_output ? '· phát ra chân SPI' : '· mô phỏng, chưa ra chân';
  const sent = r && ['simulated', 'tx_attempted'].includes(r.spi_outcome);
  const bytes = $('bytes');
  bytes.textContent = sent ? r.spi_bytes.split(' ').map(b => `0x${b}`).join(' ') : '-- --';
  bytes.className = 'bytes' + (sent ? '' : ' idle');
  document.querySelectorAll('#mapping tbody tr').forEach(tr => tr.classList.toggle('hit', !!sent && tr.dataset.letter === r.label));
  if (!r) $('spiDetail').textContent = 'Chưa gửi lệnh nào.';
  else if (sent) $('spiDetail').textContent = `${s.spi.physical_output ? 'Đã phát' : 'Mô phỏng phát'} lệnh ${ACTIONS[r.spi_action] || r.spi_action} cho chữ ${r.label}.`;
  else $('spiDetail').textContent = `Không gửi lệnh: ${SPI_REASON[r.spi_reason] || r.spi_reason || r.spi_outcome}.`;
  rail('spi', s.spi.fault ? 'bad' : sent && s.spi.active_command ? 'ok' : s.spi.context_valid ? 'wait' : '',
    s.spi.fault ? 'Bộ phát lỗi' : sent && s.spi.active_command ? `Lệnh ${r.spi_bytes}` : s.spi.context_valid ? 'Sẵn sàng nhận lệnh' : 'Đang khoá');
  const n = s.spi.counts;
  const hidden = s.spi.suppressed_control_frames;
  $('counts').textContent = `lệnh ${n.command} · STOP ${n.stop} · heartbeat ${n.heartbeat} · lỗi ${n.failed}` + (hidden == null ? '' : ` · khung điều khiển không phát: ${hidden}`);
  const events = $('events');
  events.replaceChildren();
  for (const e of [...s.spi.events].reverse()) {
    const li = document.createElement('li');
    li.className = e.kind;
    li.textContent = `${e.kind.toUpperCase()} ${e.hex_bytes} · ${e.reason}`;
    events.appendChild(li);
  }

  $('controller').textContent = c.status === 'none' ? c.reason_vi : `Người điều khiển: ${c.identity} — ${c.reason_vi}`;
  const faces = $('faces');
  faces.replaceChildren();
  for (const f of s.faces) {
    const li = document.createElement('li');
    const tag = document.createElement('span'); tag.className = `tag ${f.label}`; tag.textContent = f.label;
    const name = document.createElement('span'); name.textContent = f.identity === 'UNKNOWN' ? 'chưa rõ danh tính' : f.identity;
    const note = document.createElement('small'); note.textContent = f.person_id == null ? 'chưa gắn với khung người' : `khung người ${f.person_id}`;
    li.append(tag, name, note);
    faces.appendChild(li);
  }
  const ratio = s.hand.scale_ratio == null ? '' : ` · cỡ tay/thân ${s.hand.scale_ratio.toFixed(2)} (ngưỡng ${s.hand.min_scale_ratio})`;
  const wristSeen = s.hand.wrist_visibility == null ? '' : ` · độ tin cậy cổ tay ${s.hand.wrist_visibility.toFixed(2)}`;
  const posed = s.hand.pose_confirmed == null ? '' : ` · cánh tay Pose ${s.hand.pose_confirmed ? 'khớp' : 'không khớp'} bàn tay`;
  $('handDetail').textContent = `${count} khung người · tay: ${s.hand.reason_vi}${ratio}${posed}${wristSeen}`;
}

async function poll() {
  try {
    const response = await fetch('/api/state', {cache: 'no-store'});
    render(await response.json());
  } catch (error) {
    const banner = $('banner'); banner.hidden = false; banner.className = 'banner bad';
    banner.textContent = 'Mất kết nối với chương trình. Kiểm tra cửa sổ dòng lệnh còn chạy không.';
  }
  setTimeout(poll, 150);
}

async function action(name) {
  if (!key) return;
  await fetch('/api/action', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Tonghop-Key': key}, body: JSON.stringify({action: name})});
}
$('stopButton').addEventListener('click', () => action('stop'));
$('clearButton').addEventListener('click', () => action('clear'));
poll();
