# Patpat

<img align="right" height="210" alt="Patpat mascot" src="assets/mascot.png">

[![Validate](https://github.com/goiltpatpat/patpat/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/goiltpatpat/patpat/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f6f5f.svg)](LICENSE)

[English](README.md) · [ภาษาไทย](README.th.md)

**เพิ่มการพิสูจน์อีกนิด ลดการคาดเดาลงอีกเยอะ (A little more proof. A lot less guesswork.)**

Patpat คือชุด skill บนฐานหลักฐานเชิงประจักษ์ (evidence-driven skills) ที่เสริมความเฉียบคมให้ agent ที่คุณใช้อยู่แล้ว Patpat ไม่ได้ครอบ ไม่ได้แทนที่ และไม่ได้เป็น runtime ของ agent และไม่ยึดกระบวนการทำงานไปจากคุณ: โฮสต์ยังคงเป็น runtime คุณยังคงเป็นผู้ควบคุม และแต่ละ skill มีจุดเริ่มเป็นไฟล์ Markdown ธรรมดาที่อ่านและปรับแต่งได้ บางตัวมี script ขนาดเล็กที่ทำงานแบบ deterministic มาด้วย บนโฮสต์ที่ [capability map](docs/guide/capability-map.md#sticky-mode-hook-status) บันทึกว่ามี hook ของเซสชัน (ตรวจสอบบนโฮสต์จริงแล้วบน Antigravity; ตรวจสอบแล้วบางส่วนบน Codex และ Claude Code) hook ที่เปิดใช้หรือไม่ก็ได้นี้จะคงโหมด Patpat ไว้ในเทิร์นถัดไปจนกว่าคุณจะพิมพ์ `disable patpat` หรือสถานะเซสชันหมดอายุหลัง 30 วัน โดย hook นี้เพิ่มแค่บริบท ไม่ได้ให้สิทธิ์ใดๆ Patpat มอบวิจารณญาณแบบวิศวกรอาวุโส (Senior Engineer) ที่รอบคอบให้กับ Agent: เข้าใจปัญหาที่แท้จริง เลือกความลึกของงานให้เหมาะสม ทำการเปลี่ยนแปลงเฉพาะจุดที่จำเป็น พิสูจน์ผลลัพธ์บนพื้นผิวที่สำคัญจริงๆ และรายงานสิ่งที่ยังไม่ได้รับการพิสูจน์อย่างตรงไปตรงมา ครอบคลุมทั้งงานโค้ด งานใน repository งานส่งมอบประเภทเอกสารและการวิเคราะห์ ตลอดจนงานผสมผสาน ทำงานได้บน Codex, Claude Code, Grok CLI, Antigravity, Cursor และโฮสต์ที่รองรับ Agent Skills อื่นๆ

มาสคอตเป็นมิตร แต่คำถามค่อนข้างจริงจังและเจาะลึก

- **เข้าใจก่อนแก้ไข:** สำรวจ workspace จริง ค้นหาข้อตกลง (contract) ที่มีความสำคัญ และปกป้องงานที่กำลังดำเนินอยู่
- **ทำให้หลักฐานเป็นส่วนหนึ่งของงาน:** ตัดสินว่าหลักฐานใดที่จะแสดงถึงความสำเร็จก่อนลงมือทำ ทดสอบบนพื้นผิวหลัก (authoritative surface) และแยกแยะสิ่งที่พิสูจน์แล้วออกจากข้อสมมุติฐาน
- **ให้มนุษย์เป็นผู้ควบคุมเสมอ:** ปรับระดับกระบวนการทำงานให้เหมาะสมกับความเสี่ยง และไม่เปลี่ยนความสามารถทางเทคนิค (capability) ให้กลายเป็นการอนุญาต (permission) โดยพลการ

[คู่มือ (Guide)](docs/guide/README.md) · [การติดตั้งและอัปเดต](docs/guide/installing.md) · [แผนที่ความสามารถ (Capability map)](docs/guide/capability-map.md) · [อภิธานศัพท์ (Glossary)](docs/guide/glossary.md) · [Releases](https://github.com/goiltpatpat/patpat/releases) · [ความปลอดภัย](https://github.com/goiltpatpat/patpat/security/policy)

<br clear="all">

## โครงสร้างของ Patpat

```text
Protocol -> Playbooks -> Skills -> Evidence -> Host Adapters
```

| เลเยอร์ | สิ่งที่มอบให้กับ Agent |
| --- | --- |
| [Operating protocol](skills/patpat-loop/references/operating-protocol.md) | แกนกลางของวิจารณญาณ ความปลอดภัย กฎเกณฑ์เกี่ยวกับ Git และหลักฐานเชิงประจักษ์ที่ทุกเส้นทางต้องปฏิบัติตาม |
| [Playbooks](skills/patpat-loop/references/route-catalog.md) | แนวทางการตัดสินใจสำหรับสถานการณ์เฉพาะ: การแก้บั๊ก, การทำ migration, การส่งมอบ PR, ปัญหาประสิทธิภาพถดถอย, การรับช่วงต่องานในเซสชัน |
| [Skills](#เลือก-skill-ที่เหมาะสม) | จุดเริ่มต้นการทำงานที่โฟกัส 30 รูปแบบ ตั้งแต่การอ่านวิเคราะห์อย่างเดียว ไปจนถึงการตรวจ statechart และการส่งมอบงาน |
| Evidence | เครื่องมือแบบ Deterministic ที่ Agent เชื่อถือได้มากกว่าข้อสรุปของตัวเอง: เครื่องจักรสถานะสำหรับงานยาว (durable-run state machine), ตัวตรวจแผน/CI/Automation (`verify_plan.py`, `verify_cicd.py`, `verify_automation.py`), Floor Guard v2 ระดับ AST (`unslop_ast_check.py`), assignment fencing, การพิสูจน์ด้วย TLA+/TLC และ Lean 4, และรายงานที่ผูกใบเสร็จกับ exact head |
| Host adapters | ส่วนเชื่อมต่อแบบบางสำหรับแต่ละโฮสต์ ไม่มีการกำหนดพฤติกรรมใหม่หรือให้สิทธิ์อำนาจเพิ่มเติมโดยพลการ |

แต่ละเลเยอร์สามารถจำกัดขอบเขตของเลเยอร์ก่อนหน้าได้ แต่ไม่มีเลเยอร์ใดที่สามารถลดทอนความเข้มงวดของเกตความปลอดภัยลงได้

## เริ่มต้นใช้งานอย่างรวดเร็ว

ต้องการ Python 3.11 ขึ้นไป ติดตั้ง เริ่มเซสชัน**ใหม่** และยืนยันว่า Agent มองเห็น Patpat แล้ว (การมีชื่อแพ็กเกจอยู่ในรายการเพียงอย่างเดียวไม่ได้พิสูจน์ว่าถูกค้นพบตอน prompt)

| โฮสต์ | การติดตั้ง | วิธีเรียกใช้ |
| --- | --- | --- |
| Codex | `codex plugin marketplace add goiltpatpat/patpat` แล้วตามด้วย `codex plugin add patpat@patpat` | `$patpat` |
| Claude Code | `claude plugin marketplace add goiltpatpat/patpat` แล้วตามด้วย `claude plugin install patpat@patpat` | `/patpat:patpat` |
| Grok CLI | `grok plugin install goiltpatpat/patpat --trust` | `/patpat` |
| Antigravity | จาก [clean clone](docs/guide/installing.md#antigravity): `agy plugin validate <clone>` แล้วตามด้วย `agy plugin install <clone>` | `/patpat` หรือ UI ของโฮสต์ |
| Cursor | Customize → From GitHub Repository → `goiltpatpat/patpat` | `/patpat` |
| โฮสต์ Agent Skills อื่นๆ | `python3 scripts/install_skills.py --target <proven skills dir> --dry-run` จากนั้นรันซ้ำโดยไม่ต้องใส่ `--dry-run` | `Use patpat to ...` |

การเรียกใช้ในเซสชันใหม่บน Claude Code และ Cursor รวมถึงการ live import ของ Cursor ยังไม่ได้รับการยืนยันโดยโปรเจกต์นี้ สำหรับ [คู่มือการติดตั้ง](docs/guide/installing.md) จะครอบคลุมเรื่อง local trees, portable packages, การอัปเดต, การถอนการติดตั้ง และพฤติกรรมของ hook ในแต่ละโฮสต์ ส่วน Agent ที่จะติดตั้ง Patpat ให้ปฏิบัติตาม [`AGENTS.md`](AGENTS.md)

จากนั้น มอบหมายงานที่เฉพาะเจาะจง:

```text
$patpat reproduce this timeout, fix the cause, and verify the result. local only
$patpat explain where this request is validated and what could bypass it
$patpat plan the migration, identify the risks, and tell me what evidence we need
$patpat can our checkout charge a customer twice? show me the path
```

## คำแนะนำการใช้งานให้ได้ผลลัพธ์ที่ดีที่สุด

Patpat ไม่ได้ทำให้ Agent "ฉลาดขึ้นในอากาศ" แต่มันแปลงความสามารถของ Agent ให้กลายเป็นงานที่พิสูจน์ได้และเชื่อถือได้จริง

```text
Agent ทั่วไป:  "แก้ให้แล้วครับ! เทสผ่านหมด"
เมื่อใช้ Patpat: "ยืนยันต้นตอที่ auth.ts:42 | พิสูจน์หน้า checkout จริงที่ 390px แล้ว | ความเสี่ยงที่เหลือ: ยังไม่ได้ทดสอบ staging cache TTL"
```

เลือกใช้ให้พอดีกับระดับงานของคุณ:

### เลือกระดับการใช้งานให้เหมาะกับคุณและโจทย์

| กลุ่มผู้ใช้ / ประเภทงาน | จุดเริ่มต้นที่แนะนำ | คุณค่าที่ได้จริง |
| --- | --- | --- |
| **คนทั่วไปและงานที่ไม่ใช่โค้ด** (เอกสาร, วิจัย, วิเคราะห์, วางแผน) | `/patpat` (หรือ `$patpat`) + ระบุผลลัพธ์ที่ต้องการ + `plan first` | กรอบคิดเป็นระบบ แยกชัดระหว่างข้อเท็จจริงกับข้อสมมุติฐาน (`confirmed` / `inferred` / `unknown`) โดยไม่มีพิธีการของ Git ผ่าน [แนวทางสำหรับงานทั่วไป](skills/patpat-loop/references/general-task-judgment.md) |
| **นักพัฒนาและวิศวกรประจำวัน** (แก้บั๊ก, สร้างฟีเจอร์, รีแฟกเตอร์, งาน UI/API) | ใช้ `patpat-inspect` สำหรับคำถามแบบอ่านอย่างเดียว; ใช้ `/patpat` + ระบุพื้นผิวพิสูจน์ + `local only` เมื่อต้องแก้โค้ด | พิสูจน์สาเหตุที่แท้จริงก่อนแก้ แก้เฉพาะจุดที่จำเป็น และมีหลักฐานยืนยันบนแอปหรือชุดทดสอบจริง |
| **วิศวกรระดับ Staff / Principal และระบบความเสี่ยงสูง** (Migration, Auth, Concurrency, งานข้ามหลายเลเยอร์) | `/patpat` + `patpat-architect` / `patpat-statechart` / `patpat-run` / `patpat-review` | ตรวจเงื่อนไขสถานะด้วย TLA+/TLC และ Lean 4, เกราะ Floor Guard v2 + ตัวตรวจ CI/Automation, บันทึก checkpoint ลง Git สำหรับงานยาว, รีวิวอิสระ 2 แกน และคุม blast radius อย่างรัดกุม |

### 5 แนวปฏิบัติที่ใช้ได้ผลทันที

- **เลือกความลึกให้เหมาะกับงาน (Proportionality):** สำหรับคำถามง่ายๆ การตรวจสอบ หรือการสำรวจโค้ด ให้เรียก [`patpat-inspect`](skills/patpat-inspect/SKILL.md) โดยตรงเพื่ออยู่ในโหมดอ่านอย่างเดียว เก็บเต็มลูป `/patpat` ไว้สำหรับงานที่ต้องพิสูจน์สาเหตุและยืนยันผล และปล่อยให้ Patpat วิ่งแบบ fast-track อัตโนมัติสำหรับงานแก้เล็กที่ย้อนกลับได้โดยไม่เพิ่มพิธีการเกินจำเป็น
- **ระบุพื้นผิวการยืนยันผลลัพธ์ล่วงหน้า (Authoritative proof surface):** บอก Agent ให้ชัดเจนว่าอะไรคือของจริงที่จะชี้ขาดความสำเร็จ (เช่น พฤติกรรมบนเบราว์เซอร์จริง, integration tests หรือผลยิง HTTP contract จริง) ไม่ใช่แค่ "บิลด์ผ่าน"
- **ควบคุมขอบเขตด้วย Safety Modifiers:** เติม `local only` เพื่อห้าม push/เปิด PR, ใช้ `plan first` เพื่อตรวจแผนก่อนแตะโค้ด หรือพิมพ์ `disable /patpat` เมื่อต้องการปิดโหมด
- **เรียกใช้ Skill เฉพาะทางโดยตรงเมื่อรู้ชิ้นงานที่ต้องการ:** เช่น [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) สำหรับแผนภาพสถาปัตยกรรม, [`patpat-statechart`](skills/patpat-statechart/SKILL.md) สำหรับตรวจ race condition, [`patpat-review`](skills/patpat-review/SKILL.md) สำหรับรีวิวเชิงท้าทาย หรือ [`patpat-unslop`](skills/patpat-unslop/SKILL.md) เพื่อตัดคำฟุ่มเฟือยในเอกสารและ diff
- **แยกสภาพแวดล้อมให้ขาดเมื่อเขียนแบบคู่ขนาน:** งานเขียนคู่ขนานต้องใช้ Git worktree ที่แยกกัน หรือ sandbox ที่โฮสต์บังคับใช้ การแบ่งแค่ชื่อไฟล์ในโฟลเดอร์เดียวกันไม่ถือเป็นการแยกสภาพแวดล้อม หากไม่มี isolation ให้คงการสำรวจแบบอ่านอย่างเดียวเป็นคู่ขนานได้ แต่ให้งานเขียนถอยกลับมาทำทีละขั้นแบบเรียงลำดับ

## การใช้งาน Patpat บน Antigravity

เมื่อสภาพแวดล้อม **Google Antigravity** ของคุณรองรับ slash commands, เครื่องมือเบราว์เซอร์ และ multi-agent swarm คุณสามารถจับคู่กับ Patpat ได้อย่างลงตัว โดยเรียก `/patpat` เมื่อมี slash command หรือเรียกจาก UI ของโฮสต์ (ดู [วิธีเรียกใช้บน Antigravity](docs/guide/installing.md#invocation))

### คอมโบ `/swarm + /patpat`

Swarm ที่ไม่มีกรอบควบคุมก็เหมือนเชฟมือไว 5 คนที่แย่งกันหั่นของบนเขียงเดียว การจับคู่ `/swarm` กับ `/patpat` ช่วยแยกสเตชันให้ผู้เขียนแต่ละคน มีสัญญาการพิสูจน์ชัดเจน และมีผู้ตรวจอิสระคอยชิมจานจริงก่อนส่งมอบ:

- **`/swarm`** กระจายงานให้ผู้เชี่ยวชาญหลายสายทำงานพร้อมกัน (UI, Backend, Security, Verification) ซึ่งหากไม่มีกรอบกลางอาจเสี่ยงแก้ไฟล์ชนกันและปิดงานโดยไม่มีหลักฐานครบ
- **`/patpat`** เพิ่มวินัยเชิงโครงสร้าง: บังคับ Phase 1 สำรวจแบบอ่านอย่างเดียวก่อนแก้, แยก worktree หรือ sandbox ของโฮสต์ (และถอยกลับเป็นงานเขียนเรียงลำดับหากไม่มี isolation), กำหนด 5-Field Proof Contract ทุกชิ้นงาน และผ่านเกตตรวจสอบอิสระก่อนปิดงาน

| ขนาดและลักษณะงาน | สูตรที่แนะนำ | เหตุผล |
| --- | --- | --- |
| **งานข้ามหลายเลเยอร์หรืองานความเสี่ยงสูง** (UI + Backend + Security + Data, รีแฟกเตอร์ใหญ่, การตรวจระบบจริง) | **`/swarm` + `/patpat`** (บน worktree หรือ sandbox ที่แยกขาด) | ผู้เชี่ยวชาญคู่ขนานช่วยแบ่งงานย่อยที่เป็นอิสระต่อกัน ขณะที่สัญญาการพิสูจน์และการรีวิวอิสระช่วยคุมคุณภาพผลลัพธ์รวมก่อนส่งมอบ |
| **งานเล็ก แก้ไฟล์เดียว หรือถาม-ตอบเร็วๆ** | **`/patpat` แบบ Agent เดียว** (หรือ `patpat-inspect`) | Swarm ใช้โควต้าคูณตามจำนวน worker งานขนาดเล็กจึงเรียบง่ายกว่า ประหยัดกว่า และคุมบริบทได้กระชับกว่าเมื่อใช้ Agent เดียว |

### สูตรจับคู่คำสั่ง Antigravity ที่ใช้บ่อย

ใช้ร่วมกับเวิร์กโฟลว์ของโฮสต์ในเวอร์ชัน Antigravity ที่รองรับ:

| การจับคู่ | เหมาะสำหรับ |
| --- | --- |
| `/swarm` + `/patpat` | งานปรับปรุงข้ามหลายเลเยอร์และการตรวจสอบหลายมุมมอง (Design, Security, Verification) บน worktree หรือ sandbox ที่แยกขาด |
| `/plan` + `/patpat` | เคลียร์โจทย์ที่ยังกำกวม โครงสร้างข้อมูล และข้อแลกเปลี่ยนให้จบก่อนเริ่มแก้โค้ดแม้แต่บรรทัดเดียว |
| `/browser` + `/patpat` | บังคับใช้หลัก **Proof over Proxy**: ตรวจพิกเซลจริง, layout, contrast และการใช้งานจริงบนเบราว์เซอร์แทนการเชื่อแค่ unit test หรือ build log |
| `/goal` + `/patpat` | ขับเคลื่อนงานยาวหรืองานข้ามคืนหลายเฟส (`patpat-run`) ที่มี checkpoint และหยุดในสถานะพร้อม merge |
| `/compact` + `/patpat` | รักษา context window ให้สะอาดในเซสชันยาวๆ; `patpat-run` จะ flush สถานะและใบเสร็จหลักฐานลงดิสก์ก่อน compact เพื่อให้หลักฐานไม่หายเมื่อย่อบริบทหรือเริ่มเซสชันใหม่ |

### เคล็ดลับการใช้งานบน Antigravity

- **บรีฟ worker ให้กระชับ:** ให้ Coordinator ถือภาพรวมของโปรโตคอล แล้วส่งให้แต่ละ worker เฉพาะขอบเขตงานย่อย เงื่อนไขสำคัญ (invariants) และ 5-Field Proof Contract แทนการให้ทุก worker โหลดเอกสารอ้างอิงทั้งหมดซ้ำๆ
- **ใช้ `patpat-reviewer` เป็นสายตาที่สองแบบคลีนรูม:** Antigravity โหลด subagent แบบอ่านอย่างเดียวที่แถมมากับปลั๊กอิน ([`agents/patpat-reviewer.md`](agents/patpat-reviewer.md)) เพื่อใช้ท้าทาย diff และหลักฐานการพิสูจน์ในบริบทใหม่โดยไม่แก้ไฟล์ในโปรเจกต์
- **เข้าใจขอบเขตของ Hook บน Antigravity:** ไฟล์ `hooks.json` ที่รากรีโป้ลงทะเบียนทั้ง `PreToolUse` safety guard และ `PreInvocation` sticky hook สำหรับ Antigravity แล้ว (ต้องมี `python3` บน `PATH`; ดู [สถานะ Sticky-mode hook](docs/guide/capability-map.md#sticky-mode-hook-status)) หากเปิดเซสชันใหม่หรือไม่มี `python3` ให้พิมพ์ `/patpat` อีกครั้ง

### ตัวอย่าง Prompt พร้อมใช้บน Antigravity

```text
/patpat สำรวจเส้นทางการรีเฟรช auth token และชี้ทุกจุดที่อาจถูก bypass ได้ โดยไม่แก้ไฟล์ (local only)
/browser /patpat แก้ปัญหาหน้า checkout ล้นจอบนมือถือ แล้วพิสูจน์ภาพเรนเดอร์จริงที่ความกว้าง 390px และ 1280px. local only
/swarm /patpat ทำ Phase 1 ตรวจสอบ UI, API contract และความปลอดภัยแบบอ่านอย่างเดียว แยกงานเขียนลง worktree หรือ sandbox ที่แยกขาด ลงมือแก้ และพิสูจน์ทุกจุดบนแอปจริง. local only
```

## การทำงาน

```text
FRAME -> INSPECT -> PROOF CONTRACT -> ACT -> VERIFY
VERIFY -> REPORT เมื่อการแก้ไขเกิดขึ้นเฉพาะที่ (local), ย้อนกลับได้ (reversible), และไม่ต้องการส่งมอบ (not shipping)
VERIFY -> REVIEW ก่อนการส่งมอบ, งานที่มีความเสี่ยงสูง, หรือ durable-run LEARN | REPORT
REVIEW -> LEARN? -> เสนอและรอการอนุมัติ -> แก้ไขหลังได้รับอนุมัติ -> VERIFY -> REVIEW -> REPORT
```

- **เลือกความลึกที่เหมาะสมให้อัตโนมัติ:** การแก้คำผิดจะได้การตรวจสอบแบบรวดเร็ว ส่วนงานด้าน Auth, ระบบเงิน (billing), migration และงานที่มีผลกระทบเป็นวงกว้าง จะต้องผ่านการออกแบบและการรีวิวอิสระก่อนเสมอ Patpat จะประเมินจากสัญญาณความเสี่ยงโดยไม่ต้องให้ผู้ใช้มาคอยเลือกโหมด
- **พิสูจน์ก่อนแก้ไข:** Agent จะระบุสมมุติฐานที่ต้องการยืนยัน (claim), พื้นผิวที่ใช้พิสูจน์ (surface), การกระทำ (action), ผลการสังเกตที่คาดหวัง (expect) และการคืนค่าระบบ (cleanup) ก่อนที่จะลงมือแก้โค้ด การบิลด์ผ่านเป็นเพียงสัญญาณสนับสนุน แต่ไม่ได้พิสูจน์พฤติกรรมที่ผู้ใช้มองเห็นจริง แถบเขียวเป็นเพียงสัญญาณ ไม่ใช่ข้ออ้าง
- **ความล้มเหลวจะเปลี่ยนแผน:** หากหลักฐานล้มเหลว จะถูกจำแนกว่าเป็นข้อบกพร่องของการนำไปใช้ (implementation defect), ข้อบกพร่องของตัวตรวจสอบ (verifier defect) หรืออุปสรรคของสภาพแวดล้อม (environment blocker) แล้วระบบจะย้อนกลับไปยังขั้นตอนแรกสุดที่ไม่ถูกต้อง การล้มเหลวซ้ำเดิม 3 ครั้งจะหยุดการทำงานและระบุหลักฐานที่จำเป็นต้องมีเพื่อดำเนินการต่อ
- **รายงานอย่างตรงไปตรงมา:** ทุกข้อกล่าวอ้างสำคัญจะถูกระบุว่า `confirmed`, `inferred` หรือ `unknown` และผลลัพธ์ของงานจะถูกระบุว่า `verified`, `partially verified`, `implemented but not verified` หรือ `not implemented`
- **ครอบคลุมมากกว่างานโค้ด:** สำหรับเอกสาร การวิเคราะห์ และงานส่งมอบอื่นๆ Patpat จะใช้วิจารณญาณเดียวกันผ่าน [แนวทางสำหรับงานทั่วไป (general task guidance)](skills/patpat-loop/references/general-task-judgment.md) โดยไม่ต้องผ่านกระบวนการของ Git

**คำสั่งของคุณเป็นตัวควบคุมการส่งมอบงาน:** การเปิดใช้งานเป็นการอนุญาตให้เข้าสู่ลูป การพิสูจน์ และการยืนยันผล การทำ commit และสร้าง PR ต้องมีเจตนาในการส่งมอบ (delivery intent); คำสั่งแบบข้ามคืน (overnight) หรือ "don't stop" หมายถึงให้ยืนยันผล รีวิว เปิด PR และหยุดเมื่อพร้อม merge; การ merge ต้องมีคำว่า land หรือ merge ชัดเจน; `local only` จะจำกัดการทำงานให้อยู่เฉพาะที่เครื่อง และ `disable /patpat` จะเป็นการปิดการทำงานของ Patpat

## เลือก Skill ที่เหมาะสม

`/patpat` จะจัดเส้นทางงานให้คุณโดยอัตโนมัติ แต่คุณสามารถเรียกใช้ skill ได้โดยตรงเมื่อทราบประเภทของงานอยู่แล้ว มีเพียง `patpat-inspect` ที่โหลดจากคำขอภาษาธรรมดาได้บนทุก host ส่วนบน Claude Code และ Cursor ทางเข้า Patpat (`patpat`, `patpat-loop`) ก็โหลดได้เช่นกัน skill อื่นต้องเรียกด้วยชื่อ เช่น `/patpat:patpat-debug` บน Claude Code, `/patpat-debug` บน Cursor หรือ `$patpat-debug` บน Codex:

| งานที่ต้องการทำ | Skill |
| --- | --- |
| อธิบายว่าโค้ดทำงานอย่างไรหรือทำไมถึงเขียนแบบนี้ โดยไม่มีการแก้ไขไฟล์ | [`patpat-inspect`](skills/patpat-inspect/SKILL.md) |
| แก้ไขบั๊กที่สร้างซ้ำได้จากสาเหตุที่แท้จริง (root cause) | [`patpat-debug`](skills/patpat-debug/SKILL.md) |
| สร้างฟีเจอร์หรือทำการ refactor ที่มีขอบเขตชัดเจน 1 จุด | [`patpat-change`](skills/patpat-change/SKILL.md) |
| ตกลงการออกแบบ, contract หรือแนวทางการ migration ให้เรียบร้อยก่อน | [`patpat-architect`](skills/patpat-architect/SKILL.md) |
| พิสูจน์ข้ออ้างอิงบนแอปพลิเคชันหรือ artifact จริง | [`patpat-verify`](skills/patpat-verify/SKILL.md) |
| รับการรีวิวโค้ดอย่างเป็นอิสระและตั้งคำถามเชิงท้าทาย | [`patpat-review`](skills/patpat-review/SKILL.md) |
| วาดแผนภาพสถาปัตยกรรม, workflow หรือวงจรชีวิตระบบ (lifecycle) | [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) |
| ตรวจสอบว่า flow ติดขัด/ละเมิดกฎ (TLA+/TLC) หรือตรวจสอบกราฟการพิสูจน์ Lean 4 | [`patpat-statechart`](skills/patpat-statechart/SKILL.md) |
| ขับเคลื่อนหรือสานต่องานยาวที่แบ่งเป็นหลายเฟส | [`patpat-run`](skills/patpat-run/SKILL.md) |
| Commit และเปิด PR หลังงานผ่านการยืนยันผลแล้ว | [`patpat-ship`](skills/patpat-ship/SKILL.md) |

ทักษะการวาดแผนภาพ (diagram) และ statechart ทำงานร่วมกันเป็นคู่: แผนภาพวงจรชีวิตสามารถใช้เป็นจุดเริ่มต้นสร้าง statechart ด้วย label เดียวกัน และเมื่อพบกฎที่ถูกละเมิด จะส่งผลกลับมายังแผนภาพเป็นเรื่องราวแบบนำทางที่ระบุจุดที่ flow ผิดพลาด

<details>
<summary>ดูรายการ Skill ทั้งหมด 30 รายการ (แยกตามเฟสงานและวิธีเรียกใช้)</summary>

Skill ทั้งหมดจัดเก็บแบบแบน (flat) ภายใต้ [`skills/`](skills/) เพื่อให้ทุกโฮสต์ค้นพบได้ตรงกัน ตารางด้านล่างจัดกลุ่มตาม **เฟสของกระบวนการทำงาน (Workflow Phase)** และ **นโยบายการเรียกใช้ (Invocation)** (`Model-invoked` สามารถโหลดจากคำขอภาษาธรรมดาบนโฮสต์ที่รองรับ; `Explicit-only` ตั้งค่า `disable-model-invocation: true` และต้องเรียกใช้ด้วยชื่อโดยตรง)

#### Entry (จุดเริ่มต้น)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat`](skills/patpat/SKILL.md) | Model-invoked (explicit entry) | คำสั่งย่อ (slash alias) สำหรับเข้าสู่ลูป Patpat |
| [`patpat-loop`](skills/patpat-loop/SKILL.md) | Model-invoked (explicit entry) | รันลูปการทำงานวิศวกรรมเต็มรูปแบบบนฐานหลักฐาน |

#### Inspect & Plan (สำรวจและวางแผน)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat-inspect`](skills/patpat-inspect/SKILL.md) | Model-invoked | อธิบาย ตรวจสอบ (audit) หรือวินิจฉัยพฤติกรรมโค้ดโดยไม่แก้ไขไฟล์ |
| [`00-workspace-mapper`](skills/00-workspace-mapper/SKILL.md) | Explicit-only | สร้างหรืออัปเดตดัชนีหลักฐานของ workspace ที่ `.patpat/context-graph.json` |
| [`patpat-impact`](skills/patpat-impact/SKILL.md) | Explicit-only | ไล่ตรวจสอบและพิสูจน์ผลกระทบ (blast radius) และสัญญาปลายน้ำโดยไม่แก้ไขไฟล์ |
| [`patpat-plan`](skills/patpat-plan/SKILL.md) | Explicit-only | ออกแบบและจัดลำดับเฟสงานที่พิสูจน์หักล้างได้โดยยังไม่ลงมือทำจริง |
| [`patpat-architect`](skills/patpat-architect/SKILL.md) | Explicit-only | สรุปสถาปัตยกรรม การย้ายระบบ และสัญญาก่อนเขียนโค้ด หรือสแกนโอกาสปรับปรุงแบบอ่านอย่างเดียว |
| [`patpat-interrogate`](skills/patpat-interrogate/SKILL.md) | Explicit-only | ท้าทายสถาปัตยกรรม การออกแบบ และการเปลี่ยนแปลงจากมุมมองเชิงปรปักษ์โดยไม่แก้ไขไฟล์ |

#### Build & Debug (พัฒนาและแก้บั๊ก)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat-change`](skills/patpat-change/SKILL.md) | Explicit-only | พัฒนาฟีเจอร์ รีแฟกเตอร์เฉพาะจุด หรือแก้บั๊กที่รู้สาเหตุแล้วพร้อมหลักฐานชัดเจน |
| [`patpat-debug`](skills/patpat-debug/SKILL.md) | Explicit-only | สร้างซ้ำบั๊ก พิสูจน์สาเหตุที่แท้จริง และแก้ไขพร้อมหลักฐานรันไทม์ |
| [`patpat-perf`](skills/patpat-perf/SKILL.md) | Explicit-only | วินิจฉัยประสิทธิภาพถดถอยหรือปรับปรุงค่าตัวเลขเทียบกับเกณฑ์ฐานที่วัดเทียบกันได้ |
| [`patpat-game-builder`](skills/patpat-game-builder/SKILL.md) | Explicit-only | สร้างชิ้นส่วนเกมที่เล่นได้จริง และพิสูจน์กฎกับเส้นทางการเล่นจริง |
| [`patpat-run`](skills/patpat-run/SKILL.md) | Explicit-only | ขับเคลื่อน บันทึก checkpoint สานต่อ หรือรับช่วงงานหลายเฟสผ่าน state machine แบบ deterministic |
| [`patpat-engineer`](skills/patpat-engineer/SKILL.md) | Explicit-only | ปฏิบัติงานย่อยเฉพาะส่วนที่ได้รับมอบหมายภายใต้ขอบเขตและสัญญาพิสูจน์ชัดเจน |
| [`patpat-arena`](skills/patpat-arena/SKILL.md) | Explicit-only | แข่งขันแนวทางที่แยกกันจากโจทย์เดียวกัน แล้วสังเคราะห์และพิสูจน์ผลลัพธ์ 1 เดียว |
| [`patpat-swarm`](skills/patpat-swarm/SKILL.md) | Explicit-only | กระจายงานย่อยหรือการแข่งขันแบบคู่ขนาน แล้วส่งรายงานสรุปรวม 1 ฉบับ |

#### Verify & Review (พิสูจน์และรีวิว)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat-verify`](skills/patpat-verify/SKILL.md) | Explicit-only | พิสูจน์ข้ออ้างบนชิ้นงานหลักหรือพื้นผิวผู้ใช้จริง |
| [`patpat-verifier`](skills/patpat-verifier/SKILL.md) | Explicit-only | สร้างหรือดูแลรักษาตัวตรวจสอบเฉพาะของโปรเจกต์ที่รันทดสอบระบบจริง |
| [`patpat-formal-verify`](skills/patpat-formal-verify/SKILL.md) | Explicit-only | สร้างหรือดูแลรักษาชุดตรวจสอบโมเดลแบบ formal สำหรับเงื่อนไขสถานะหรือ concurrency ที่สำคัญ |
| [`patpat-review`](skills/patpat-review/SKILL.md) | Explicit-only | ท้าทายการเปลี่ยนแปลง diff และหลักฐานอย่างเป็นอิสระโดยไม่แก้ไขไฟล์ |
| [`patpat-unslop`](skills/patpat-unslop/SKILL.md) | Explicit-only | ตัดเนื้อหาส่วนเกินออกจากเอกสารวิศวกรรม ข้อความ PR และ diff |
| [`patpat-ablate`](skills/patpat-ablate/SKILL.md) | Explicit-only | ตรวจวัดและตัดทอนไฟล์คำสั่งเอเจนต์ (`AGENTS.md`, rules, skills) ให้เป็นตัวบังคับเชิงกลด้วย `ablate_audit.py` และ blinded 3-arm ablation |

#### Ship & Learn (ส่งมอบและเรียนรู้)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat-ship`](skills/patpat-ship/SKILL.md) | Explicit-only | Commit และเปิดหรืออัปเดต PR เมื่อมีเจตนาส่งมอบ; merge เฉพาะเมื่อระบุชัดเจน; ออกแบบ ปรับความแข็งแกร่ง และตรวจสอบ CI/CD pipeline (`verify_cicd.py`) |
| [`patpat-learn`](skills/patpat-learn/SKILL.md) | Explicit-only | แปลงความล้มเหลวหรือข้อแก้ไขที่เกิดซ้ำให้เป็นข้อจำกัดเชิงโครงสร้างที่เล็กที่สุด |

#### Diagrams, Statecharts & Meta (แผนภาพ, Statechart และเมตา)

| Skill | การเรียกใช้ | วัตถุประสงค์ |
| --- | --- | --- |
| [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) | Explicit-only | เปลี่ยนโจทย์ แผนงาน หรือโค้ดเบสให้เป็นแผนภาพ HTML/SVG แบบอินเทอร์แอคทีฟ |
| [`patpat-statechart`](skills/patpat-statechart/SKILL.md) | Explicit-only | จำลองสถานะด้วย TLA+/TLC หรือตรวจกราฟพิสูจน์ Lean 4 (`v4.34.1`) และแสดงจุดบกพร่องเป็นแผนภาพ Mermaid/Pele |
| [`patpat-skill`](skills/patpat-skill/SKILL.md) | Explicit-only | สร้างหรือปรับปรุง agent skill ที่นำกลับมาใช้ซ้ำได้พร้อมการพิสูจน์พฤติกรรม |
| [`patpat-eval`](skills/patpat-eval/SKILL.md) | Explicit-only | ประเมินการกระตุ้น ผลลัพธ์ และเส้นทางเรียกเครื่องมือ (`EXACT`/`IN_ORDER`/`ANY_ORDER`) ด้วยการทดลองอิงหลักฐาน |
| [`patpat-automation`](skills/patpat-automation/SKILL.md) | Explicit-only | ออกแบบหรือขึ้นโครงระบบอัตโนมัติแบบ fail-closed พร้อม Safe Outputs, การแยกส่วนแบบ CaMeL และ `verify_automation.py` โดยยังไม่เปิดใช้งาน |
| [`patpat-setup`](skills/patpat-setup/SKILL.md) | Explicit-only | ตรวจสอบโฮสต์ปัจจุบัน และติดตั้ง ตรวจความถูกต้อง อัปเดต หรือลบ Patpat |

</details>

<details>
<summary>ดูรายการ Playbooks ทั้งหมด</summary>

| Playbook | สำหรับ |
| --- | --- |
| [Investigation](skills/patpat-loop/playbooks/investigation.md) | การอธิบายแบบอ่านอย่างเดียว: ทำงานอย่างไร อยู่ที่ไหน ใครเป็นเจ้าของ รวมถึงการตรวจ runtime & trace forensics |
| [Rationale forensics](skills/patpat-loop/playbooks/rationale-forensics.md) | ทำไมโค้ดจึงมีรูปแบบปัจจุบัน ยึดจากโค้ดจริงก่อน |
| [Defect](skills/patpat-loop/playbooks/defect.md) | สร้างข้อผิดพลาดซ้ำ พิสูจน์สาเหตุที่แท้จริง แก้ไขด้วยหลักฐานรันไทม์ |
| [Regression first](skills/patpat-loop/playbooks/regression-first.md) | มีการทดสอบที่ทำงานเร็วและแน่นอน: เขียนเทสที่ล้มเหลวก่อน แล้วจึงเขียนโค้ดแก้ |
| [Performance](skills/patpat-loop/playbooks/performance.md) | ความช้าที่วัดค่าได้เทียบกับเกณฑ์มาตรฐานเดิม |
| [Metric hillclimb](skills/patpat-loop/playbooks/metric-hillclimb.md) | ปรับปรุงเมตริกตัวเดียวอย่างต่อเนื่อง โดยยอมรับผลลัพธ์ที่ดีขึ้นทีละก้าว |
| [Blast radius](skills/patpat-loop/playbooks/blast-radius.md) | สิ่งที่การเปลี่ยนแปลงอาจส่งผลกระทบ พิสูจน์จริงแทนการคาดเดา |
| [Architecture change](skills/patpat-loop/playbooks/architecture-change.md) | สัญญา การย้ายระบบ หรือการออกแบบใหม่ที่ต้องลงตัวก่อนเริ่มเขียนโค้ด |
| [Bounded change](skills/patpat-loop/playbooks/bounded-change.md) | พฤติกรรมใหม่หรือพฤติกรรมที่เปลี่ยนไปจากโครงสร้างข้อมูลที่ระบุ |
| [Behavior-preserving refactor](skills/patpat-loop/playbooks/behavior-preserving-refactor.md) | ปรับเปลี่ยนโครงสร้างโดยไม่เปลี่ยนพฤติกรรมการทำงานเดิม |
| [Prototype](skills/patpat-loop/playbooks/prototype.md) | โค้ดร่างแบบใช้แล้วทิ้งที่ช่วยให้การตัดสินใจด้านการออกแบบมีราคาถูกลง |
| [Visual equivalence](skills/patpat-loop/playbooks/visual-equivalence.md) | ความเท่าเทียมกันของ UI ระดับพิกเซลระหว่างการนำไปใช้งานสองแบบ |
| [Bespoke workflow](skills/patpat-loop/playbooks/bespoke-workflow.md) | ไม่มี playbook เฉพาะที่ตรงกับงาน: ให้ออกแบบลำดับขั้นตอนที่พิสูจน์หักล้างได้ |
| [Multi-phase run](skills/patpat-loop/playbooks/multi-phase-run.md) | งานที่ครอบคลุมหลายเฟส มี checkpoint หรือเป็นกราฟงานที่ทนทาน |
| [Session pickup](skills/patpat-loop/playbooks/session-pickup.md) | สานต่องานของตัวเองที่ถูกขัดจังหวะ |
| [Session takeover](skills/patpat-loop/playbooks/session-takeover.md) | รับช่วงต่องานที่กำลังดำเนินการจากสถานะสดของ repository |
| [Pause safely](skills/patpat-loop/playbooks/pause-safely.md) | หยุดพักงานที่กำลังทำอยู่อย่างปลอดภัยโดยไม่เปิด PR หรือ merge |
| [PR drive](skills/patpat-loop/playbooks/pr-drive.md) | จัดการข้อคิดเห็นของ PR ที่ได้รับอนุญาต; land เฉพาะเมื่อได้รับคำขอชัดเจน |
| [PR readiness handoff](skills/patpat-loop/playbooks/pr-handoff.md) | นำ PR ไปสู่สถานะพร้อม merge ที่ผ่านการยืนยัน แล้วส่งมอบการควบคุมกลับ |
| [Worktree cleanup](skills/patpat-loop/playbooks/worktree-cleanup.md) | ลบ Git worktree ที่ถูก merge หรือละทิ้งแล้ว |
| [Arena](skills/patpat-loop/playbooks/arena.md) | ประชันแนวทางที่แยกกันจากโจทย์เดียวกัน แล้วสังเคราะห์ผลลัพธ์ที่ผ่านการยืนยัน |
| [Swarm](skills/patpat-loop/playbooks/swarm.md) | จัดการงานคู่ขนานหรือการแข่งขัน แล้วรวมเป็นรายงานฉบับเดียว |
| [Autopilot](skills/patpat-loop/playbooks/autopilot.md) | จัดการคิวงานหรือ stack ที่ผ่านการยืนยัน; merge เฉพาะเมื่อระบุชื่อชัดเจน |
| [Issue loop](skills/patpat-loop/playbooks/issue-loop.md) | คัดกรองและสร้างข้อผิดพลาดซ้ำจาก issue; หยุดชั่วคราวจนกว่าจะเปิดใช้ PR เริ่มต้นเป็นแบบร่าง |
| [Default delivery](skills/patpat-loop/playbooks/default-delivery.md) | เมื่อมีเจตนาส่งมอบ ให้ commit และเปิด PR ที่พร้อมใช้งาน 1 รายการหลังผ่าน verify และ review |
| [Authorized delivery](skills/patpat-loop/playbooks/authorized-delivery.md) | Merge PR ที่ผ่านการยืนยันและผ่าน provider gate ของ repo เฉพาะเมื่อมีคำสั่ง land หรือ merge ชัดเจน |
| [Independent review](skills/patpat-loop/playbooks/independent-review.md) | ท้าทายการนำไปใช้และหลักฐานโดยไม่มีการแก้ไขไฟล์ |
| [Skill change](skills/patpat-loop/playbooks/skill-change.md) | เขียนหรือแก้ไขไฟล์ SKILL.md |
| [Behavioral evaluation](skills/patpat-loop/playbooks/behavioral-eval.md) | ทดสอบว่า skill ถูกกระตุ้นและทำงานถูกต้องตามพฤติกรรมหรือไม่ |
| [Project verifier](skills/patpat-loop/playbooks/project-verifier.md) | สร้างหรือซ่อมแซมตัวพิสูจน์เฉพาะของโปรเจกต์เทียบกับระบบจริง |
| [Learning](skills/patpat-loop/playbooks/learning.md) | เข้ารหัสความล้มเหลวที่เกิดซ้ำให้เป็นข้อจำกัดที่ทนทานและเล็กที่สุด |
| [Automation design](skills/patpat-loop/playbooks/automation-design.md) | ออกแบบระบบอัตโนมัติแบบ fail-closed สำหรับการเชื่อมต่อที่ระบุ |
| [Build a playable slice](skills/patpat-game-builder/playbooks/build-playable-slice.md) | ลูปเกมแบบ end-to-end ที่เล็กที่สุดสำหรับโจทย์ที่ระบุ |
| [Diagnose gameplay](skills/patpat-game-builder/playbooks/diagnose-gameplay.md) | ค้นหาสถานะแรกของเกมที่เบี่ยงเบนไปจากผลลัพธ์ที่คาดหวัง |
| [Verify a playthrough](skills/patpat-game-builder/playbooks/verify-playthrough.md) | พิสูจน์กฎ การควบคุม ภาพ และพฤติกรรมบนรันไทม์เป้าหมายแยกกัน |
| [Visual iteration](skills/patpat-game-builder/playbooks/visual-iteration.md) | ปรับปรุงงานภาพของเกมตามที่ร้องขอเทียบกับเงื่อนไขที่ถูกล็อกไว้ |

</details>

## การรันแบบต่อเนื่องและการประสานงาน (Durable runs and coordination)

[`patpat-run`](skills/patpat-run/SKILL.md) คือเครื่องจักรสถานะตามมาตรฐาน library ไม่ใช่เพียงรายการตรวจสอบที่เป็นข้อความธรรมดา ระบบจะปฏิเสธการ `ACT` หากไม่มีสัญญาการพิสูจน์ (proof contract), ปฏิเสธการ `REVIEW` หากไม่มีไฟล์หลักฐานที่ผูกกับเนื้อหาปัจจุบัน และปฏิเสธการเสร็จสิ้นงานหากไม่ผ่านการรีวิวอิสระ ข้อขัดข้องที่เกิดขึ้นซ้ำเดิมเป็นครั้งที่สามจะหยุดการรันทันที และงานสามารถกู้คืนได้แม้สูญเสีย context เนื่องจากสถานะถูกเก็บไว้ใน Git metadata แทนที่จะอยู่ในข้อความสนทนา

โปรแกรมที่ครอบคลุมหลาย PR จะใช้แผนงานแบบ checked JSON ที่ถูกตรวจสอบแล้ว โดยระบบจัดเก็บโปรแกรมจะตรวจสอบ dependencies, ไฟล์ที่ครอบครอง, พื้นผิวการพิสูจน์, หลักฐานที่ตรงกับ commit head ล่าสุด, เกตการรีวิว และสิทธิ์ในการส่งมอบ รวมถึงกั้นขอบเขตงานแต่ละชิ้นด้วย generation token และเมื่อส่วนที่ต้องพึ่งพาเปลี่ยน head หลักฐานปลายน้ำจะถือเป็นโมฆะทันที กฎการกั้นขอบเขตนี้ได้รับการตรวจสอบโมเดลด้วย TLA+ แล้ว ระบบจัดเก็บจะประสานสถานะเท่านั้น แต่ไม่ได้สร้าง Agent หรือมอบสิทธิ์อำนาจ ดูเพิ่มเติมที่ [durable runs](docs/guide/06-durable-runs.md) และ [earned parallelism](docs/guide/07-earned-parallelism.md)

บทบาทของ Agent สองบทบาทที่ช่วยรักษางานแบบคู่ขนานให้ซื่อตรง: `patpat-engineer` จะครอบครองงานย่อยส่วนหนึ่งและส่ง artifact กลับไปยังผู้รับผิดชอบการรวมระบบ และบทบาทผู้รีวิว ([`patpat-review`](skills/patpat-review/SKILL.md)) ซึ่งเป็นโหมดอ่านอย่างเดียวที่จะพยายามทำลายผลลัพธ์และหลักฐานให้ล้มเหลว ผู้ปฏิบัติงานย่อย (workers) จะไม่มีสิทธิ์ ship งาน ผู้ควบคุมหลัก (parent) เท่านั้นที่จะเป็นผู้ยืนยันผลลัพธ์ที่รวมแล้ว สำหรับ host-specific reviewer adapters มีระบุไว้ใน [capability map](docs/guide/capability-map.md#host-adapter-boundary)

## ขอบเขตที่ Patpat จะหยุด (Where Patpat stops)

Patpat ไม่เปลี่ยนความสามารถทางเทคนิคให้กลายเป็นสิทธิ์อำนาจ และไม่อ้างผลลัพธ์เกินกว่าที่หลักฐานแสดง:

- **Patpat มีหน้าที่ชี้แนะ แต่โฮสต์เป็นผู้บังคับใช้:** Patpat ประกอบด้วยคำสั่งและสคริปต์แบบ deterministic ข้อความไม่สามารถหยุดการแก้ไขโค้ดได้ มีเพียงเกตที่โฮสต์บังคับใช้เท่านั้นที่ทำได้ และปัจจุบันยังไม่มีเกตการแก้ไขโค้ดดังกล่าวส่งมอบมา
- **ยังไม่มีการอ้างผลการวัดประสิทธิภาพที่เป็นทางการ:** ยังไม่มีการเผยแพร่เกณฑ์มาตรฐานเปรียบเทียบการทำงานของ Agent ระหว่างการใช้และไม่ใช้ Patpat
- **ทำหน้าที่ประสานงาน แต่ไม่ได้รัน Agent เอง:** การ spawn, ตรวจสอบ, ปลุก, จัดตารางเวลา และยกเลิก worker เป็นหน้าที่ของโฮสต์
- **การเขียนแบบคู่ขนานต้องการสภาพแวดล้อมที่แยกขาด:** Arena, swarm และ autopilot ต้องการ Git worktree ที่แยกกัน หรือ sandbox ที่โฮสต์บังคับใช้ มิฉะนั้นจะถอยกลับมาทำงานแบบเรียงลำดับทีละงาน
- **การกระทำที่มีความเสี่ยงสูงจะหยุดพักรอการยืนยันเสมอ:** การ deploy ขึ้น production, การเผยแพร่แพ็กเกจ, การ force-push, การลบข้อมูล, การหมุนเวียน secrets และการเปลี่ยนแปลง auth หรือระบบเงินที่มีความเสี่ยง ต้องได้รับการอนุมัติอย่างชัดเจน และข้อผิดพลาดจริงของ CI จะบล็อกการ merge เสมอ
- **ไม่มีการตั้งค่าโมเดลล่วงหน้า (No model presets):** Worker จะสืบทอดโมเดลจาก parent เว้นแต่คุณหรือโฮสต์จะเป็นผู้เลือก ดูที่ [การเลือกโมเดล](skills/patpat-setup/SKILL.md#model-choice)
- **ขอบเขตที่ปฏิเสธอย่างชัดเจน (Documented rejections):** ฟีเจอร์และรูปแบบการออกแบบที่ตั้งใจให้อยู่นอกขอบเขตถูกบันทึกไว้ใน [`.out-of-scope/`](.out-of-scope/)

## แบบจำลองความเชื่อถือและสิทธิ์ความปลอดภัย (Trust model)

| คำถาม | คำตอบ |
| --- | --- |
| มีการเขียนข้อมูลลงที่ใดบ้าง? | ใน working tree ของคุณ สำหรับงานที่ร้องขอเท่านั้น สถานะการรันต่อเนื่องจะอยู่ใต้ Git metadata (`.git/patpat/` หรือ Git directory ของ worktree นั้นๆ) โหมดของเซสชันจะอยู่ใต้โฟลเดอร์ข้อมูล plugin ของโฮสต์ ส่วน `.patpat/context-graph.json` จะถูกสร้างขึ้นเฉพาะเมื่อคุณร้องขอแผนผัง workspace เท่านั้น |
| มีข้อมูลอะไรออกจากเครื่องบ้าง? | ไม่มีการส่ง telemetry ใดๆ การส่งมอบจะใช้คำสั่ง `git push` และเรียก GitHub ผ่าน CLI `gh` ของคุณ การรัน statechart ดั้งเดิมครั้งแรกจะดาวน์โหลด Java และ TLC ผ่าน mise ส่วนลิงก์ต้นทางของแผนภาพจะสอบถามไปยัง public GitHub API เฉพาะเมื่อคุณเลือกใช้งานเท่านั้น |
| มีอะไรที่คงอยู่ข้ามเซสชันบ้าง? | บนโฮสต์ที่ [capability map](docs/guide/capability-map.md#sticky-mode-hook-status) บันทึกว่ามี hook โหมด Patpat จะคงอยู่ในเทิร์นถัดไปของเซสชันนั้นและหลัง resume จนกว่าคุณจะพิมพ์ `disable patpat` หรือสถานะเซสชันหมดอายุหลัง 30 วัน ส่วนโฮสต์อื่นต้องเรียก Patpat ใหม่อีกครั้ง |
| ผลลัพธ์ได้รับการพิสูจน์อย่างไร? | บนพื้นผิวหลัก (authoritative surface): ผ่านแอปพลิเคชันจริง artifact จริง หรือชุดทดสอบจริง ไม่ใช่การสรุปความ และจำเป็นต้องมีการรีวิวอิสระก่อนการส่งมอบและสำหรับงานที่มีความเสี่ยงสูง |

## สิ่งที่ต้องใช้ (Requirements)

| การใช้งาน | สิ่งที่จำเป็นต้องมี |
| --- | --- |
| Core skills, hooks, durable runs, diagrams, saved model checks และการ replay | Python 3.11 ขึ้นไป, standard library เท่านั้น |
| Native statechart, TLA+ model checking และกราฟพิสูจน์ Lean 4 | Node 22.18 ถึง 22.x หรือ 23.6+ (หรือ Bun 1.1.5+, Deno 2+), Java 11+, และ TLC (mise ติดตั้งให้อัตโนมัติในการรันครั้งแรก หรือกำหนด `TLA2TOOLS`); ส่วน Lean `v4.34.1` ใช้เฉพาะตอน extract `.lean` สด (การ replay ใช้แค่ Node) |
| การเรนเดอร์ statechart จากใบเสร็จที่บันทึกไว้ | Node 22.18 ถึง 22.x หรือ 23.6+ และรัน `npm ci` ใน `skills/patpat-statechart/scripts` |
| การส่งมอบงานและการตรวจสอบ PR | `git` และ `gh` CLI ที่ยืนยันตัวตนแล้ว |

## การขยายการทำงานและการตรวจสอบ (Extend and validate)

รันคำสั่งตรวจสอบข้อตกลงของ repository ด้วย `python3 scripts/validate.py --self-test` ดูรายการตรวจสอบเพิ่มเติมในระดับ local ได้ที่ [คู่มือการติดตั้ง](docs/guide/installing.md#verification) และ [CI workflow](https://github.com/goiltpatpat/patpat/blob/main/.github/workflows/validate.yml) เป็นรายการอ้างอิงหลัก สำหรับ [การขยายความสามารถของ Patpat](docs/guide/extending.md) และ [การขยายและประเมินผล](docs/guide/08-extend-and-evaluate.md) จะอธิบายวิธีการเพิ่ม skill หรือ playbook รวมถึงวิธีทดสอบการจัดเส้นทางและพฤติกรรม หลักการทำงานจะอยู่ใน [`skills/patpat-loop/principles/`](skills/patpat-loop/principles/) ซึ่งเป็นเอกสารอ้างอิง ไม่ใช่ skill ที่ถูกค้นพบโดยตรง

## ความปลอดภัย การสนับสนุน และการมีส่วนร่วม (Security, support, and contributions)

รายงานช่องโหว่ด้านความปลอดภัยอย่างเป็นส่วนตัวผ่าน [นโยบายความปลอดภัย (security policy)](https://github.com/goiltpatpat/patpat/security/policy) ห้ามใส่ secrets, log ส่วนตัว หรือรายละเอียดของช่องโหว่ใน public issue โดยตรง รองรับ branch `main` ปัจจุบันและ release ที่ถูกติดแท็กล่าสุด การเปิด Pull Request ควรจำกัดขอบเขตให้กระชับและแนบหลักฐานเชิงประจักษ์สำหรับการเปลี่ยนแปลงที่เสนอมาเสมอ

## สัญญาอนุญาต (License)

MIT.
