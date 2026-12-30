"""Build local, face-free PDF/PPTX slides from the frozen PAD evidence snapshots.

No camera, model inference, cloud access or modification of source evidence.
PPTX text and shapes remain editable; no optional office Python packages needed.
"""

import argparse
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    'test': 'docs/evidence/pad-solo-test-20261210-summary.json',
    'recorded': 'docs/evidence/pad-recorded-demo-20261210-summary.json',
}
C = dict(ink='132C44', blue='126A99', green='187B59', red='B84343',
         amber='E3B247', muted='526878', pale='EDF3F7', white='FFFFFF')
EMU_X, EMU_Y = 12192000, 6858000
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_evidence(data):
    """Reject a filtered table masquerading as the full 80-attempt snapshot."""
    test, recorded = data['test'], data['recorded']
    counts = test['all_attempts']['counts']
    outcomes = counts['final_decisions']
    if counts['trials_total'] != 80 or sum(outcomes.values()) != 80:
        raise ValueError('Presentation requires the full 80-attempt source snapshot')
    if counts['binary_trials'] + counts['nonresponse_trials'] != 80:
        raise ValueError('Binary and nonresponse partition must cover all attempts')
    if counts['nonresponse_trials'] != len(test['nonresponse_trials']):
        raise ValueError('Every nonresponse must remain in the source evidence')
    if counts['by_ground_truth']['LIVE']['total'] != 20 or any(
            group['total'] != 20 for group in counts['by_attack_type'].values()):
        raise ValueError('The frozen solo protocol requires 20 attempts per type')
    d = test['all_attempts']['denominators']
    groups = counts['by_ground_truth']
    for key, truth in [('apnrr_percent', 'SPOOF'), ('bpnrr_percent', 'LIVE')]:
        expected = dict(numerator=groups[truth]['unprocessed'], denominator=groups[truth]['total'])
        if d[key] != expected:
            raise ValueError('Nonresponse denominator must use all original attempts')
    if sum(t['frames'] for t in recorded['trials']) != recorded['total_pad_frames']:
        raise ValueError('Recorded demo frame coverage mismatch')
    if recorded['completed_demo_ids'] != 4 or recorded['unmeasured_pilot_ids'] != 16:
        raise ValueError('Four recorded demonstrations do not complete a 20-ID pilot')
    if len(recorded['recording']['clips']) != 4:
        raise ValueError('Recorded source clips are incomplete')
    return data


def load_evidence(root=ROOT):
    return validate_evidence({k: json.loads((root / p).read_text()) for k, p in SOURCES.items()})


def number(value, places=2):
    return f'{value:.{places}f}'.replace('.', ',')


def text(slide, x, y, w, h, value, size=20, color='ink', bold=False, align='left'):
    slide.append(dict(kind='text', x=x, y=y, w=w, h=h, text=str(value), size=size,
                      color=C.get(color, color), bold=bold, align=align))


def rect(slide, x, y, w, h, color):
    slide.append(dict(kind='rect', x=x, y=y, w=w, h=h, color=C.get(color, color)))


def page(title, index, subtitle=''):
    slide = []
    rect(slide, 0, 0, 1, 1, 'white')
    rect(slide, .05, .067, .045, .008, 'blue')
    text(slide, .05, .098, .9, .075, title, 29, bold=True)
    if subtitle:
        text(slide, .05, .185, .9, .05, subtitle, 13, 'muted')
    rect(slide, .05, .928, .9, .0015, 'pale')
    text(slide, .05, .947, .83, .025, 'P01 · Webcam laptop · 10/12/2026 · Phạm vi: Face Anti-Spoofing', 9, 'muted')
    text(slide, .9, .947, .05, .025, f'{index:02d} / 08', 9, 'muted', align='right')
    return slide


def table(slide, headers, rows, x=.05, y=.28, w=.9, rh=.072, widths=None, size=17):
    widths = widths or [1 / len(headers)] * len(headers)
    for i, row in enumerate([headers, *rows]):
        rect(slide, x, y + i * rh, w, rh - .003, 'ink' if i == 0 else ('pale' if i % 2 else 'white'))
        left = x
        for value, fraction in zip(row, widths):
            text(slide, left + .012, y + i * rh + .015, w * fraction - .02,
                 rh - .018, value, size if i else size - 2,
                 'white' if i == 0 else 'ink', bold=i == 0)
            left += w * fraction


def build_slides(data):
    validate_evidence(data)
    test, recorded = data['test'], data['recorded']
    all_attempts = test['all_attempts']; counts = all_attempts['counts']
    timing = all_attempts['timing']; d = all_attempts['denominators']
    slides = []
    s = page('FACE ANTI-SPOOFING', 1, 'BÀN GIAO PHẦN PAD · Báo cáo và video minh chứng')
    text(s, .065, .30, .87, .16, 'Phân biệt người thật với\nảnh in, ảnh màn hình và video phát lại', 28, bold=True)
    for x, value, label in [(.065, '80', 'lượt test thực tế'), (.365, '4', 'loại trình diện'),
                            (.665, number(timing['fps_processed']), 'FPS trên bộ 80 lượt')]:
        rect(s, x, .55, .27, .19, 'pale')
        text(s, x + .02, .572, .23, .07, value, 34, 'blue', True)
        text(s, x + .02, .673, .23, .035, label, 15)
    text(s, .065, .81, .87, .06, 'Thiếu bằng chứng → UNKNOWN; kết quả PAD không tự cấp quyền điều khiển.', 16, 'muted')
    slides.append(s)

    s = page('Từ khung hình đến bằng chứng PAD', 2, 'YuNet + MiniFASNetV2 pretrained + Temporal Decision; không train lại trong đợt này')
    nodes = [('Webcam', 'BGR gốc\n640 × 480'), ('YuNet', 'Phát hiện mặt\nTheo dõi track'),
             ('Quality / Crop', 'Kiểm tra chất lượng\nGiữ preprocessing'), ('MiniFASNetV2', '80 × 80, BGR\nfloat32, 0–255'),
             ('Temporal', 'Bằng chứng ổn định\nLIVE / SPOOF / ?')]
    for i, (title, body) in enumerate(nodes):
        x = .05 + i * .183
        rect(s, x, .30, .166, .22, 'pale')
        text(s, x + .01, .325, .146, .05, title, 16, 'blue', True)
        text(s, x + .01, .41, .146, .10, body, 12)
        if i < 4:
            text(s, x + .166, .37, .017, .04, '›', 20, 'blue', True, 'center')
    text(s, .06, .60, .88, .08, 'Score LIVE ≥ 0,9 · SPOOF ≤ 0,2 · ở giữa: chưa chắc', 22, bold=True)
    text(s, .06, .70, .88, .12, 'Profile temporal_negative_latch: đủ frame và thời gian mới kết luận.\nBằng chứng SPOOF đáng tin cậy chặn LIVE; mâu thuẫn giữ UNKNOWN.\nTách danh tính, active challenge và quyền điều khiển khỏi phép đo PAD.', 17)
    slides.append(s)

    s = page('Cách kiểm thử: một người, 80 lượt', 3, 'Một trial là một lần trình diện khoảng 8 giây; không đếm frame thành trial độc lập')
    table(s, ['Loại', 'Lượt'], [['Người thật', '20'], ['Ảnh in', '20'],
          ['Ảnh điện thoại', '20'], ['Video phát lại', '20']], w=.41, widths=[.76, .24], size=17)
    text(s, .52, .28, .43, .06, 'Cố định trước khi đo', 21, 'blue', True)
    text(s, .52, .37, .43, .28, '• Code, model, ngưỡng và policy\n• Nhãn thật khai trước từng lượt\n• Reset trạng thái giữa các trial\n• Nguồn điện thoại T01 giữ riêng E/V\n• Giữ lỗi và mọi non-response', 17)
    rect(s, .05, .72, .9, .13, 'pale')
    text(s, .065, .735, .865, .105, '5 điều kiện × 4 lượt / loại: normal 60 cm / 0°; bright 60 cm / −15°;\nlow 60 cm / +15°; normal 45 cm / −15°; normal 80 cm / +15°.\nKhoảng cách, góc, ánh sáng khai báo xấp xỉ; ảnh in mới theo xác nhận người thử.', 14)
    slides.append(s)

    s = page('Kết quả trên đủ 80 lượt', 4, '19 LIVE · 55 SPOOF · 6 UNKNOWN; chưa quan sát giả mạo có passive/temporal LIVE trong 60 lượt')
    for x, color, label in [(.05, 'green', 'LIVE'), (.20, 'red', 'SPOOF'), (.38, 'amber', 'UNKNOWN')]:
        rect(s, x, .255, .022, .022, color)
        text(s, x + .033, .249, .14, .04, label, 14)
    live = counts['by_ground_truth']['LIVE']['final_decisions']
    groups = [('Người thật', live)] + [(label, counts['by_attack_type'][key]['final_decisions'])
              for key, label in [('PRINT', 'Ảnh in'), ('PHONE_PHOTO', 'Ảnh điện thoại'), ('REPLAY_VIDEO', 'Video phát lại')]]
    for i, (name, values) in enumerate(groups):
        y = .33 + i * .115
        text(s, .05, y + .017, .25, .06, name, 18)
        x = .31
        for status, color in [('LIVE', 'green'), ('SPOOF', 'red'), ('UNKNOWN', 'amber')]:
            value = values.get(status, 0)
            if value:
                width = .54 * value / 20
                rect(s, x, y, width, .07, color)
                text(s, x, y + .012, width, .05, value, 18,
                     'ink' if status == 'UNKNOWN' else 'white', True, 'center')
                x += width
        text(s, .88, y + .015, .07, .05, '/ 20', 15, 'muted')
    text(s, .05, .82, .9, .065, 'Binary: 74/80 = 92,5% có kết quả. Sáu UNKNOWN tách riêng.\nT03_P01_018 có điều kiện nhiều mặt chưa xác minh; giữ nguyên trong bộ nguồn.', 15, 'muted')
    slides.append(s)

    s = page('Chỉ số: luôn giữ tử số và mẫu số', 5, 'APCER/BPCER dưới đây chỉ tính trên quyết định binary; non-response báo riêng trên đủ 80 lượt')
    keys = [('APCER ảnh in', 'apcer_print_percent'), ('APCER ảnh điện thoại', 'apcer_phone_photo_percent'),
            ('APCER video phát lại', 'apcer_replay_video_percent'), ('BPCER người thật', 'bpcer_percent')]
    table(s, ['Phân loại PAD', 'Lỗi / mẫu', 'Tỷ lệ'],
          [[label, f'{d[key]["numerator"]}/{d[key]["denominator"]}', number(all_attempts['metrics'][key], 0) + '%'] for label, key in keys],
          w=.56, widths=[.61, .23, .16], size=16)
    for y, key, label in [(.29, 'apnrr_percent', 'APNRR'), (.48, 'bpnrr_percent', 'BPNRR')]:
        rect(s, .66, y, .29, .155, 'pale')
        text(s, .68, y + .012, .25, .038, label, 14, 'muted', True)
        text(s, .68, y + .065, .25, .058,
             f'{d[key]["numerator"]}/{d[key]["denominator"]} = {number(all_attempts["metrics"][key])}%', 23, 'blue', True)
    text(s, .05, .72, .9, .12, f'12.267 frame / 642,260 giây → {number(timing["fps_processed"])} FPS.\nPAD inference p95 {number(timing["inference_ms"]["p95"], 3)} ms; pipeline p95 {number(timing["pipeline_ms"]["p95"], 3)} ms.\nBinary accuracy 74/74 có điều kiện; không phải accuracy 100% trên cả 80 lượt.', 17)
    slides.append(s)

    s = page('Video minh chứng: bốn clip, 66 giây', 6, 'Phiên ghi hình riêng, dùng lại nguồn đã thử; không cộng vào mẫu số của bộ test 80 lượt')
    names = ['Người thật', 'Ảnh in', 'Ảnh điện thoại', 'Video phát lại']
    table(s, ['Trình diện', 'Kết quả cuối', 'Frame PAD', 'FPS PAD'],
          [[name, row['final_decision'], row['frames'], number(row['avg_fps'])]
           for name, row in zip(names, recorded['trials'])],
          widths=[.37, .25, .2, .18], size=18)
    text(s, .05, .69, .9, .065, f'560 frame PAD · {number(recorded["aggregate_pad_fps"])} FPS xử lý · video ghi 15 FPS.\n995 frame video được ghép nguyên thứ tự, không cắt; có phụ đề, không âm thanh.', 16)
    rect(s, .05, .79, .9, .09, 'pale')
    text(s, .065, .805, .87, .065, 'Mở MP4 bên ngoài slide. Giữ cả UNKNOWN: lượt phát lại có 124/132\nframe temporal UNKNOWN dù kết quả cuối SPOOF; chưa ổn định suốt lượt.', 15)
    slides.append(s)

    s = page('Lỗi còn lại và giới hạn', 7, 'Không xóa UNKNOWN, không quy mọi lỗi cho ánh sáng chói khi chưa có phép đo')
    table(s, ['Trial nguồn', 'Nguyên nhân cuối'], [
        ['T01_P01_013', 'Thiếu vùng crop'], ['T02_P01_001', 'LOW_QUALITY'],
        ['T02_P01_006', 'LOW_QUALITY'], ['T02_P01_008', 'LOW_QUALITY'],
        ['T03_P01_018', 'Nhiều mặt; chưa xác minh'], ['T04_P01_001', 'LOW_QUALITY']],
        w=.56, rh=.065, widths=[.43, .57], size=15)
    text(s, .66, .28, .29, .06, 'Phạm vi đã đo', 21, 'blue', True)
    text(s, .66, .38, .29, .36, 'Một người P01.\nMột webcam / điện thoại.\nNguồn tấn công lặp lại.\nChưa đo trong run này:\nactive challenge, danh tính,\nquyền, Jetson / IP camera.', 16)
    text(s, .05, .82, .9, .06, 'Muốn giảm non-response: validation mới + ablation từng yếu tố trước test mới.\nGiữ checkpoint/ngưỡng hiện tại; không tune bằng tập test vừa xem.', 15, 'muted')
    slides.append(s)

    s = page('Bàn giao cho phần tích hợp', 8, 'Kết quả PAD là bằng chứng theo track; không tự trở thành quyền điều khiển')
    rect(s, .05, .28, .43, .45, 'pale')
    text(s, .07, .305, .39, .06, 'Đầu ra đã có', 23, 'blue', True)
    text(s, .07, .405, .39, .26, '• PassivePAD + Temporal Decision\n• Cấu hình / model hash cố định\n• Báo cáo 80 lượt và non-response\n• Video demo 66 giây\n• Checkpoint runtime: 640 test PASS', 17)
    text(s, .54, .30, .41, .06, 'Bên nhận cần kiểm tra', 23, 'blue', True)
    text(s, .54, .405, .41, .28, 'BGR gốc + timestamp monotonic.\nTrack/epoch và thời hạn bằng chứng.\nUNKNOWN / lỗi → không chấp nhận LIVE.\nDanh tính và quyền là lớp riêng.\nĐổi nguồn / Jetson cần benchmark lại.', 17)
    text(s, .05, .81, .9, .07, 'Có minh chứng phần PAD trong phạm vi đã thử.\nChưa khẳng định chống giả mạo tuyệt đối, đạt chuẩn hoặc bảo đảm điểm số.', 18, 'muted')
    slides.append(s)
    return slides


def validate_slides(slides):
    if len(slides) != 8:
        raise ValueError('Expected eight slides')
    for slide in slides:
        for item in slide:
            if min(item['x'], item['y'], item['w'], item['h']) < 0 or item['x'] + item['w'] > 1.001 or item['y'] + item['h'] > 1.001:
                raise ValueError('Slide element lies outside the canvas')


def write_pdf(slides, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Rectangle
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42})
    with PdfPages(output, metadata={'Title': 'Face Anti-Spoofing — P01', 'Author': 'PAD project'}) as pdf:
        for slide in slides:
            fig = plt.figure(figsize=(13.333333, 7.5))
            ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(1, 0); ax.axis('off')
            for item in slide:
                if item['kind'] == 'rect':
                    ax.add_patch(Rectangle((item['x'], item['y']), item['w'], item['h'], color='#' + item['color'], linewidth=0))
                else:
                    offset = {'left': 0, 'center': .5, 'right': 1}[item['align']]
                    ax.text(item['x'] + offset * item['w'], item['y'], item['text'],
                            fontsize=item['size'], color='#' + item['color'], va='top', ha=item['align'],
                            fontweight='bold' if item['bold'] else 'normal', linespacing=1.22)
            pdf.savefig(fig); plt.close(fig)


GROUP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
         '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
         '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def relationship(entries):
    base = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(
        f'<Relationship Id="{rid}" Type="{base}{kind}" Target="{target}"/>' for rid, kind, target in entries) + '</Relationships>'


def shape_xml(item, index):
    x, y = round(item['x'] * EMU_X), round(item['y'] * EMU_Y)
    w, h = round(item['w'] * EMU_X), round(item['h'] * EMU_Y)
    props = (f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
             '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>')
    tx = ''
    if item['kind'] == 'rect':
        props += f'<a:solidFill><a:srgbClr val="{item["color"]}"/></a:solidFill><a:ln><a:noFill/></a:ln>'
    else:
        props += '<a:noFill/><a:ln><a:noFill/></a:ln>'
        align = {'left': 'l', 'center': 'ctr', 'right': 'r'}[item['align']]
        rpr = (f'<a:rPr lang="vi-VN" sz="{round(item["size"] * 100)}" b="{int(item["bold"])}">'
               f'<a:solidFill><a:srgbClr val="{item["color"]}"/></a:solidFill><a:latin typeface="DejaVu Sans"/></a:rPr>')
        paragraphs = ''.join(f'<a:p><a:pPr algn="{align}"><a:lnSpc><a:spcPct val="110000"/></a:lnSpc></a:pPr>'
                             f'<a:r>{rpr}<a:t xml:space="preserve">{escape(line)}</a:t></a:r></a:p>'
                             for line in item['text'].split('\n'))
        tx = '<p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"/><a:lstStyle/>' + paragraphs + '</p:txBody>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{index}" name="Element {index}"/><p:cNvSpPr/><p:nvPr/>'
            f'</p:nvSpPr><p:spPr>{props}</p:spPr>{tx}</p:sp>')


def write_pptx(slides, output):
    entries = {}
    overrides = [('ppt/presentation.xml', 'presentationml.presentation.main'),
                 ('ppt/slideMasters/slideMaster1.xml', 'presentationml.slideMaster'),
                 ('ppt/slideLayouts/slideLayout1.xml', 'presentationml.slideLayout')]
    overrides += [(f'ppt/slides/slide{i}.xml', 'presentationml.slide') for i in range(1, len(slides) + 1)]
    entries['[Content_Types].xml'] = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + ''.join(
            f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.{kind}+xml"/>'
            for path, kind in overrides) + '</Types>')
    entries['_rels/.rels'] = relationship([('rId1', 'officeDocument', 'ppt/presentation.xml')])
    ids = ''.join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, len(slides) + 1))
    entries['ppt/presentation.xml'] = (f'<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        f'</p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="{EMU_X}" cy="{EMU_Y}" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    entries['ppt/_rels/presentation.xml.rels'] = relationship([('rId1', 'slideMaster', 'slideMasters/slideMaster1.xml')] +
        [(f'rId{i + 1}', 'slide', f'slides/slide{i}.xml') for i in range(1, len(slides) + 1)])
    cmap = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
    entries['ppt/slideMasters/slideMaster1.xml'] = (f'<p:sldMaster {NS}><p:cSld><p:spTree>{GROUP}</p:spTree></p:cSld>{cmap}'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
    entries['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = relationship([('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml')])
    entries['ppt/slideLayouts/slideLayout1.xml'] = (f'<p:sldLayout {NS} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{GROUP}'
        '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    entries['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = relationship([('rId1', 'slideMaster', '../slideMasters/slideMaster1.xml')])
    for i, slide in enumerate(slides, 1):
        entries[f'ppt/slides/slide{i}.xml'] = (f'<p:sld {NS}><p:cSld><p:spTree>{GROUP}' + ''.join(shape_xml(s, n) for n, s in enumerate(slide, 2)) +
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        entries[f'ppt/slides/_rels/slide{i}.xml.rels'] = relationship([('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml')])
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in entries.items():
            archive.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + value)


def build(output, root=ROOT):
    evidence = load_evidence(root); slides = build_slides(evidence); validate_slides(slides)
    output = Path(output); output.mkdir(mode=0o700, parents=True, exist_ok=False)
    before = {k: sha(root / p) for k, p in SOURCES.items()}
    write_pdf(slides, output / 'PAD_thuyet_trinh.pdf')
    write_pptx(slides, output / 'PAD_thuyet_trinh.pptx')
    (output / 'slide_content.json').write_text(json.dumps(slides, ensure_ascii=False, indent=2) + '\n')
    if before != {k: sha(root / p) for k, p in SOURCES.items()}:
        raise ValueError('Source evidence changed during build')
    manifest = {'schema_version': 1, 'slides': len(slides), 'scope': 'Face-free presentation; not a new evaluation',
                'source_sha256': before, 'builder_sha256': sha(Path(__file__)),
                'files': {p.name: sha(p) for p in sorted(output.iterdir())}}
    (output / 'presentation_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
