# 进度记录

> 新会话先读本页。历史原文按月保存在 [progress-archive/2026-10.md](progress-archive/2026-10.md)，包括 2026-10-26（含）之前的记录和近期长篇明细。**需要查历史时用 grep 搜归档，不要通读**，例如 `rg -n "关键词" docs/progress-archive/`（也可用 `grep -n`）。归档保留当时状态；旧“下一步”“未安装”“未合并”不代表当前状态。归档原文中的相对链接仍以原 `docs/` 目录为基准，查阅时从该目录解析。规格按需读 `docs/spec.md`。

## 当前状态总览

### 2026-12-05 3.7.0 发布

- 推送前检查（范围 `HEAD --not --remotes=origin`，15 个提交：v37 的 14 个，加上之前只在本地的 `24d3801`，它是 `feature/v37` 的起点，推 master 必然带上）：
  - 身份：作者、提交者全是 noreply，提交说明里的邮箱只有 `noreply@anthropic.com`；
  - 文件：42 个，没有中途删除的；二进制只有 `assets/sprites/v3/lift/` 10 张和 `docs/images/lift.png`；最大的 blob 是 `docs/progress.md`（约 372 KB）；没有垃圾文件和版权类扩展名；已跟踪却被忽略的 0 个；
  - 敏感信息：没装 gitleaks，用临时脚本扫新增行（2574 行，密钥 / token / 私钥 / 密码赋值 / Cookie / 邮箱 / 手机号 / 证件号 / 个人目录 / 本机用户名），对照样例 11 类全部命中；正式扫描 85 条全是 `tests/data/v37_lift_off.json` 里浮点数的小数部分（误报）；`check_private --ref HEAD` 干净；
  - ZIP 复核：SHA-256 和发布说明一致，CRC 通过，426 项；打包提交 `12fcdaf` 之后只改过 `docs/progress.md`。
- `feature/v37` 快进合并到 `master`（`feed1e0`），附注标签 `v3.7.0`（作者 noreply）。只推了 `master` 和 `v3.7.0`，没推 `backup`。远端 `master` 和标签都指向 `feed1e0`。
- Release「Shion 3.7.0」：正文就是 `build/release-notes-3.7.0.md`（逐字一致），附 `Shion-3.7.0-win64.zip`，latest，非草稿、非预发布。
- 发布后核对：重新下载的 zip 76,452,600 字节，SHA-256 `d553ef5f…2f56` 和本地、GitHub 摘要都一致；远端 603 个文件和本地逐个一致（blob 哈希）；仓库 PUBLIC，默认分支 `master`。
- 清空了 `build/pytest-tmp/`：删前扫描 6708 个目录、2226 个文件，reparse point 0 个，读不了的目录 0 个；git 测试仓库的只读对象要先去掉只读属性；目录本身保留。
- 下一步：本条发布记录只在本地，推不推等用户决定；本地分支 `feature/v37` 删不删等用户决定。后续候选见 S3 记录（拎起纹理内存）。

### 2026-12-05 3.7.0 S3：收尾、打包（真机验收通过，未推送）

- 1～4 步（提交 `c791e76`）：版本 3.7.0；`docs/spec.md` 加“拎起的动作（3.7）”，改了抱电脑那句和截图参数；三语 README 的拎起说明；`docs/images/lift.png` 改用 `apply_snapshot_lift("lift-struggle")` 出图（只换这一张）。之后用户用源码版拎过，手感没问题，参数没改。
- reviewer 审 `master...HEAD`，按用户选择修了 5 条（提交 `12fcdaf`）：
  - `SHION_V3_LIFT_MOTION=0` 现在真的和 3.6 一样：表情锁、倾斜留边、画面上移都看开关（S2 记录里“旧动作同样受益”不再成立：关掉后拎起照旧第 2 帧就没了）；
  - `Rig.lift_image` 只取一次缓存，后台 `pop` 不会让它抛 `KeyError`；
  - 下落中被按住、还没拖：仍算在空中，不提前落地；接住前掉的距离不算，松手再掉从松手处重新算；
  - `bundle_check_v3` 拎起检查挪到最后，注释写明依赖；
  - 三语 README 下载文件名改成 `Shion-3.7.0-win64.zip`。
  - 没修：拎起纹理带着用不到的预乘数组和网格（每像素约多 12 字节，拎过一次就常驻）；新素材读好前那几帧画面上移没算旧零件的腿摆角（最多多露 1～2 像素，已写进注释）。
- 全量测试：第一次（`c791e76`）`3715 passed, 1 failed, 13 skipped`，失败的 `test_typing_changes_the_picture` 还按 `key[-1]` 取 `typing_up`（S2 给 `draw_key` 末尾加了 3 项），改成 `[-4]`；第二次（`12fcdaf`）**`3717 passed, 13 skipped`**，65 分钟，日志 `build/v37-s3/full2.log`。
- 打包（`12fcdaf`）：`tools/build.py` **160 项检查通过**（新增 `frozen-lift-assets`）；`dist/Shion` 424 个文件（3.6.0 是 414，多的 10 个是 `lift/`）、170,224,495 字节；exe 版本资源 3.7.0；`dist/Shion-3.7.0-win64.zip` 76,452,600 字节 / 426 项，和 `dist/Shion` 逐文件一致、CRC 通过、含两份 LICENSE，SHA-256 `d553ef5f9b64ab2dac957d0dc9669b8695a0d0119a4ce5bf522aaf198c1f2f56`。性能 S2 已测，没重测。
- 替换器两条命令都跑了：`build/3.7.0/start_replacer.cmd`（除版本号外和 3.6.0 那份相同，目标 `D:\desktop\tools\Shion-dev`）和 `source-manifest.json`（424 个文件）。`status.json` 要等双击后才有。没演练，没对真实目录执行。
- 发布说明 `build/release-notes-3.7.0.md`（英中日，含 SHA-256），等用户审。
- 踩坑：打包和全量测试同时跑没出问题；全量要 65～75 分钟，提前放后台。
- **真机验收：用户确认通过**（双击 `build/3.7.0/start_replacer.cmd` 换上打包版后，按下面 7 项）：
  1. 抓起后挣扎约 2.5 秒，停着不动会放弃（垂手、无聊脸）；再大幅甩会重新挣扎；
  2. 左右甩时身体像钟摆一样荡过头再荡回来，腿和头发晚半拍；
  3. 快速往上提会缩腿；
  4. 来回晃三下会晕；
  5. 慢放原地鼓嘴约 1.2 秒；快甩落到任务栏，空中举手，落地鼓嘴；从高处摔会晕并冒金星；
  6. 工作中抱电脑时拎起：拎着时不抱，放下后电脑直接回来，不闪；
  7. 160 / 200 / 260 三档下都不被窗口边裁掉；手感合不合适（参数要不要调）。
- **后续候选**：拎起纹理多带预乘数组和 `gx`/`gy` 网格（每像素约多 12 字节，拎过一次就常驻，审查第 3 条）。内存没实测；下版先量 200@1.5 拎起前后的总工作集，再决定修不修。
- 发布说明用户已看过。下一步：合并到 `master`、推送、打标签 `v3.7.0`、发 Release，每一步都要用户同意。

### 2026-12-03 3.7.0 S2：拎起接进真实窗口（停下等审查，未推送）

- **先修了一个旧问题**：真 Controller 拎起后切到 `drag` 状态，底表情变 `surprised`，`Animator` 见表情变就取消拎起，第 2 帧就没了；正式版的委屈、倾斜、晃晕因此演不出来（先写测试复现再修）。现在拎起期间锁住底表情；松手后换状态用 `rebase_lift`，动作不中断。旧动作（开关关）同样受益。
- 合成：`render_affine` 补举手前景遍，`draw_key` 加变体和摆角；倾斜时画布四边留边（原来头顶会被裁）；260 / 320 满摆时脚尖会碰窗口底边，超出多少就把画面上移多少（`_v3_lift_rise`）；拎起时呆毛往后限 4°（再大被头部画布顶边削平；平时轻摆能到 8°，旧限制，没动）。
- 换算：`LiftParams.for_window(s)`，`s = 高度 × 480/512 ÷ 1403`，rig 值 = 逻辑值 ÷ s（摆角系数 × s），与 DPR 无关。逻辑初值：大幅移动 600 px/s 或 0.25 秒 90 px、缩腿 350 px/s、速度上限 3000 px/s、`swing_kick` .16、`swing_drag` .004。160 / 200 / 260 的 s 为 .10691 / .13364 / .17373，大幅移动对应 rig 5612 / 4490 / 3454。位移改为每帧喂一次（按鼠标事件喂会漏算 1000Hz 鼠标的速度）。
- 落地：由真实窗口通知；压扁归 `PetWindow`，原型 `squash=0`；“摔得远”= 300 逻辑像素（按屏幕下落距离），只影响画面；接住算 0。
- 抱电脑：拎着时是 `drag`，本来就不抱；松手回 `working` 后收尾期间整套变体跳过（手、腿、衣身），脸和余晃照旧。
- 素材：第一次拎起才在一次性后台线程读（200@1.5 同步约 55 毫秒），没好前按原零件画，读失败回退；原图读完即放，纹理每渲染器约 0.64 MB。`lift/` 进打包清单，自检加拎起两侧四阶段，`bundle_smoke` 加对应断言。
- 设置：不加开关，默认开；只留 `SHION_V3_LIFT_MOTION=0` 作对照。截图：`--gesture lift-struggle / lift-limp / lift-tuck / lift-dizzy` 配 `--side`，静帧在 `build/v37-s2/`。
- 测试：相关 19 个文件 `465 passed, 1 failed`，失败的是 `test_v3_display` 里只收 3 个参数的替身，改后该文件 `35 passed`（其余没重跑）；源码版 V3 自检通过（65 项）。没跑全量。
- 性能（用户同意后实测，`tools.v3_perf --warmup 20`，`lift-motion` 场景 30 秒，结果在 `build/v37-s2/perf.jsonl`）：160@1 60.6 FPS / 每帧 P95 10.17 ms，160@1.5 60.4 / 10.14，200@1 60.6 / 10.64，200@1.5 60.8 / 10.93，都过线（≥55 FPS、≤14 ms）。对照 200@1.5：新动作关掉 62.4 / 8.89，旧 `lift` 场景 62.4 / 11.52。偶发单帧最长 28～41 ms。只预热 5 秒的试跑 P95 是 15.5 ms，是后台预热还没做完，不算数。
- **没做**：冻结包自检（S3 打包时跑）；真机手感没人看过。
- 下一步：等审查，之后是 S3。

### 2026-12-03 3.7.0 S1：拎起新素材 + GIF 原型（停下等审查，未推送）

- 分支 `feature/v37`（主目录，从 `master` 拉）。只动 `tools/`、`assets/`、`v3proto/`，外加测试和本页；`shion/` 没动。
- 素材：`tools/v3_lift_art.py` 出 10 张切片到 `assets/sprites/v3/lift/`：举手 / 垂手各左右，缩腿左右，另加 `leg_*_kick`（原腿 + `body` 切片里残留的腿描边，不加的话踢腿会裂开）和 `body_lift` / `body_under_lift`（去臂衣身，只在原手臂膨胀 5 像素、两处小多边形和裙边以下改）。没放 `slices/`：打包清单按目录收，会改变包内容。
- 缩腿图整个人上移约 6 像素，只看边界会错，改成按躯干 / 裙子拟合“等比 + 平移”。和方案不同：手臂切片没用差异遮罩（浅色手和浅色头发分不开），改成“多边形 + 沿描边泛洪”；手臂没有校色（两边画法不同，均值不可比）。
- `rig.json` 末尾按字节插入 `lift_variants`，不进 `parts`；去掉这段与 `master` 逐字节相同（测试核对），原切片 SHA 没变。变体带 `layer`：`front`（举手）在头部之后再画一遍，其余在身体那遍。
- 动作：`v3proto/lift.py` 的 `LiftParams`（参数全在这里）+ `LiftPlay`；开关 `Settings.lift_motion` 默认关。关时用改动前 `master` 录的 15 秒输入逐位比较，12 张渲染图逐字节相同。
- 产物在 `build/v37-s1/`：`left`、`right` 各 6 个 GIF + `cheek-stretch`，各有 `actual/`（200 高、DPR 1.5，同 `texture_scale`）；静帧白 / 深底、`face-compare.png`。`python -m tools.v37_preview` 重出。
- 脸颊拉伸 + 举手：正常拎起的拉伸（横向很小、竖向 24）下手和脸颊不打架；先横拉到 60～120 再拎起时，手会盖住鼓包末端，像捂着脸。我判断可以接受，没停，等用户看 `cheek-stretch` 定。
- 测试：相关文件 `508 passed in 1045.50s (0:17:25)`；没跑全量、没测性能。
- 自检没做到的：切片边界“通道差 ≤2”只对衣身修补区成立（外缘差 0），手臂是新画的内容，压在头发上的边没有可比的底图。
- S2 要注意：① `shion/v3_layers.render_affine` 有自己的合成，举手的前景遍要在那里补，`draw_key` 要加新字段；② 速度 / 距离阈值是 rig 像素，真实窗口 200 高时约 0.13 逻辑像素 / rig 像素，直接搬会过于灵敏，且速度上限 2200 会先饱和，要重标；③ 落地改用真实窗口距离，`squash` 置 0；④ 抱电脑时跳过手臂素材，但腿和 `body_lift` 仍会换，要看；⑤ `lift/` 进打包清单。
- 放弃阶段的脸：用户选 **bored**，已设为 `LiftParams.limp_face` 默认值，GIF 已重出。
- 大幅拉伸时手盖住脸颊：用户选**随拉伸外挪**。横拉 20 以内不动，到 120 时两臂绕肩往外转 18°（`arm_out*`，只对举手素材）。
- 右鼓包大幅拉伸（横拉 60、120）时边缘发白的硬边：**3.0.0 就有的老问题，不是这次带出来的**。同样拉伸下，`v3.0.0`、`master` 右侧整图逐像素相同；`feature/v37` 关开关也与 `master` 逐像素相同，开着时横拉 120 的鼓包上沿带（手臂够不到）与 `master` 差 0 像素。按用户要求不在 3.7 修。`angry` 脸横拉 120 时脸颊里的小黑斑也是三版都有。
- 举手的手指和袖口外沿粘着的头发描边短桩：已修（`trim_stubs`，只留离填色不远的描边）。只有 `arm_l_up`、`arm_r_up` 两张切片变，其余 8 张逐字节不变；GIF 和静帧已全部重出。
- 其余参数用户定：S1 不调，S2 换算成真实窗口单位后在打包版真机上按手感调。
- **S1 收尾**。下一步：等用户审查，再进 S2。

### 2026-12-03 3.6.0 · 发布记录已推送，spec 菜单名已改，旧分支已删

- `docs/spec.md` 对话菜单一节的标题和“右键 → **对话**”都改成“互动”，版本步骤里引用这一节标题的那行同步改（`bb3e4e2`）。内容包一节的“给‘对话’菜单新增预设选项”在别的章节，没动。
- 用户同意后推送 `master`：`db8d8b7` → `bb3e4e2`（含发布记录 `8c21c52`），两个提交只改了 `docs/`，邮箱全是 noreply，远端已核对。`v3.6.0` 标签不动，仍指向 `db8d8b7`。
- 用 `git branch -d` 删除本地分支 `feature/v34`（`e5fabdf`）、`v35`（`758d471`）、`v351`（`9dcf168`）、`v36`（`db8d8b7`），没有拒绝。本地只剩 `master`。
- 本条只在本地，按用户要求不推。下一步：等用户定下一版；候选见下面 3.6.0 发布记录（spec 菜单名那条已完成）。

### 2026-12-03 诗音 3.6.0 · 已发布

- `origin/master` 从 `32e34fa` 快进到 `db8d8b7`（15 个提交），附注标签 `v3.6.0` 指向 `db8d8b7`（标签作者 noreply）。只推了 `master` 和 `v3.6.0`，没推 `backup`。
- [Shion 3.6.0](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.6.0) 于 2026-12-03T02:32:41Z（UTC）发布，标为 Latest，正文是 `build/release-notes-3.6.0.md`（菜单名已改）。附件 `Shion-3.6.0-win64.zip` 75,469,908 字节，GitHub 记录和从公开地址重新下载算出的 SHA-256 都是 `da6cdc3522be10ccf2c782de36f7166aa609b4835001f4ebbd88defdee5e11a0`，与本地包一致。
- 推送前检查（15 个提交，56 个文件，新增 1006 行）：身份全是 noreply，提交说明邮箱只有 `noreply@anthropic.com`；新增行里密钥、私钥、凭据赋值、邮箱、用户目录、手机号 / 证件号、本机用户名和机器名 0 命中（规则都用对照样例验过会命中；没装 gitleaks）；新增二进制只有三张周报图（没有文本块）；最大文件 358 KB；已跟踪却被忽略的 0。ZIP：CRC 通过、416 项（`dist/Shion` 414 个逐字节一致 + 两份 LICENSE 与仓库内容一致）、没有意外文件、内容里本机名字 0 命中。打包代码 `20c5fa7` 之后只改了三语 README 和本页。
- README 改字后只跑了 `test_session_labels`（`25 passed`），没重跑全量。
- 发布后核对：远端 `master` 与标签指向 `db8d8b7`；仓库 PUBLIC、默认分支 `master`；远端 587 个文件与本地逐个一致，没有 raw、build、dist、reference、`snacks.json`；发布正文与草稿完全一致。
- 清空了 `build/pytest-tmp/`（删前扫描 12844 个目录、4819 个文件，reparse point 0 个、读不了的目录 0 个，扫描器先用带 junction 和拒绝读取目录的对照验过；目录本身保留）。
- 没验的真机项：体检 / 周报提示被盖住、检查点停下（靠单元测试覆盖）；GitHub 页面上的英日两张周报图没人看过。
- 下一步：本条发布记录只在本地，推不推等用户决定；本地分支 `feature/v34`、`v35`、`v351`、`v36` 删不删等用户决定。后续候选：`docs/spec.md` 的“右键 → **对话**”改成“互动”；S4 审查第 4、5 条；3.5.1 记录里的候选（除已修的芯片与气泡重叠）。

### 2026-12-03 3.6.0 · 已装到 Shion-dev，真机验收通过（未推送、未发布）

- 替换器 `build/3.6.0/status.json` 为 `complete`、414 个文件，旧包保留为 `Shion-dev-before-3.6.0-20261202-215859-251987`。
- 用户在打包版上确认：互动菜单没有零食、预设对话从 1 编号（清单第 1 条）；好感等级不变（第 2 条）；周报 5 个小块和称号正常（第 3 条）；5 个以上芯片 + 读文件时不和气泡重叠、也不跳（第 4 条）。另外确认 CC 任务清单进度从 0/3 到 3/3 正常更新。
- **没在真机验**：第 5、6、7 条（体检提示被盖住、检查点停下、周报提示被盖住）手动难以触发，用户同意靠单元测试覆盖。
- 验收时发现文字不对：右键菜单那项实际叫“互动 / Interact / ふれあい”（`menu_talk`），三语发布说明写成了“对话 / Chat / 会話”，三语 README 写成了“对话 / Talk / お話”，都改成实际名字（README 提交 `5e00d58`，发布说明在被忽略的 `build/`）。README 不在 zip 里，不用重新打包。S4 记录里的“右键‘对话’”是旧写法；`docs/spec.md` 的“右键 → **对话**”这次没动。
- 用户同意推送和发布。下一步：推送前检查 → 快进合并 `master` → 附注标签 `v3.6.0` → Release。

### 2026-12-02 3.6.0 S4：收尾、打包（未推送、未发布，等打包版真机验收）

- 提交（`feature/v36`）：版本号和文档 `41c12ec`、周报三张图 `18e22a4`、审查后的断言和 spec `20c5fa7`。打包代码 `20c5fa7`，之后只改本页。
- S3 截图里文字是方框：**不是代码问题**。`build/v36-s3/shots.py` 强制 `QT_QPA_PLATFORM=offscreen`，offscreen 没有系统字体。正式入口 `--snapshot --chips demo` 和 `--chips progress --chips-side left` 的文字正常（`build/v36-s4/chips_*.png`）。
- 版本资源、应用版本、zip 名的测试都改成从 `__version__` 推，`test_windowing` 的写死断言删掉。
- 文档核对：spec 的“好感每天 33 → 23”和代码不符（预设对话每个选项各 +1，不是每天共 1），改成 1～5 级 35 / 36 / 37 / 37 / 38 → 25 / 26 / 27 / 27 / 28，同样少 10 点（S1 记录和计划里的 33 / 23 是旧说法）；体检和周报提示补了点击条件；三语 README 补了“源码安装要重新连接一次”。
- 周报图：`make_media.py --output-dir build/v36-s4/media` 生成，只拷了 `weekly.{zh,en,ja}.png`，其他图没动。我只看了中文那张。
- reviewer 审查 `master...HEAD`：没有必须修的，6 条。用户选“按建议处理”：1（降级后周报零食数会丢）写进 spec；2（升级后重启诗音）写进发布说明；3 补“引导代码源码不含反斜杠”的断言；4（以后新增收气泡路径要成对 dismiss `_speech`）、5（`dialogue._choose` 分支可合并）、6 不动。没改运行代码。
- 全量（在 `20c5fa7`）：`3631 passed, 13 skipped, 2 warnings`（1:12:18，`build/v36-s4/full.log`），没有失败和 access violation。
- 打包：159 项冒烟自检通过，25 张截图里没有零食项；包里没有 `snacks.json`（menu 只剩 `talks.json`）；exe 版本资源 3.6.0。`dist/Shion` 414 个文件、169,240,156 字节（3.5.1 是 415 个）；`dist/Shion-3.6.0-win64.zip` 75,469,908 字节 / 416 项，和 `dist/Shion` 逐文件一致、CRC 通过、含两份 LICENSE，SHA-256 `da6cdc3522be10ccf2c782de36f7166aa609b4835001f4ebbd88defdee5e11a0`。没做内存帧率实测。
- 替换器两条命令都跑了：`build/3.6.0/` 里有 `start_replacer.cmd`（目标和其余内容同 3.5.1）和 `source-manifest.json`（414 个文件）。**第三个文件 `status.json` 还没有**：它由替换器运行时写，要等双击之后。没做演练，没对真实目录执行。
- 发布说明 `build/release-notes-3.6.0.md`（英中日，含 SHA-256），**待用户审**。
- 没验：真 CC 里的 hook、打包版上的任何操作；英日两张周报图；`--chips` 截图只证明文字正常，没覆盖气泡和芯片一起出现的真实版面（看验收第 4 条）。
- 真机验收清单（退出诗音和 Claude 桌面端后双击 `build/3.6.0/start_replacer.cmd`；先确认 `status.json` 是 `complete`、414 个文件）：
  - [ ] 1. 右键“对话”里没有喂零食，预设对话从 1 开始编号
  - [ ] 2. 好感度面板显示正常，旧存档的等级没变
  - [ ] 3. 周报里没有零食小块，称号正常显示
  - [ ] 4. 5 个以上芯片 + 读文件时，芯片不和气泡重叠，也不跳
  - [ ] 5. 体检提示被别的气泡盖住之后，点诗音不会打开体检
  - [ ] 6. CC 用任务清单时在检查点点“停下”，芯片进度不丢
  - [ ] 7. 周报提示被别的台词盖住后，点诗音不打开周报
- 下一步：用户审发布说明、做真机验收。通过前不推送、不打标签、不发布；发布收尾时清空 `build/pytest-tmp/`。

### 2026-12-02 3.6.0 S3：小修 A～D（未推送，等审查）

- 提交（`feature/v36`）：C `1220d03`、B `39fcef4`、D `b940455`、A `d9cacb6`。S2 的两点回复已记：旧周报 `snacks` 忽略；周报三张图留 S4 重新生成（写进 `docs/v36-plan.md` 的 S4）。
- **A 芯片和道具气泡重叠**。根因：避让列表没有气泡小窗。没用原建议“从保留区下面排”：实测贴任务栏站时下面放不下 5 行以上（200 高），整列会跳到头顶上方。改成**整列向外移**到保留区外侧，竖直位置不变。保留区取气泡小窗外框，按静止头顶算，左右都留；小动作开着就一直留，不看会话和气泡（用户同意）。外侧超出屏幕才退回原列上下找。标签少时位置不变；判断含 10px 间距，所以 160 高从 3 行起就外移。spec 已删掉那条已知限制。
- **B 提示被盖住后仍能点开**。根因：`_health_offer` 只在“过了 `_speech.until`”时清，高优先级台词会把 `until` 往后推；`dismiss()` 后到下一个 tick 之前也没清。改成 `say()` 接受新台词就清，点击和 tick 都要求气泡里此刻正是这一类台词。`_weekly_offer` 同样的问题一起修（用户要求），敲头也走同一判断。新测试在旧 controller 上 16 条失败，修后全过。
- **C 检查点结束 / 超时时清单变化丢失**。根因：hook 的 PostToolUse 先进 `pause_gate`，清单变化附在它之后的 `tool_done` 上；stop / timeout 时直接 return，从没发出去（Esc 结束等待中的 hook 也一样）。先写的 4 条失败测试复现了。改成进检查点之前单独发一次只观察事件 `task_update`，`tool_done` 不再带 `task`（服务端仍接受旧 hook 的形式）。诗音没开、连不上、没令牌时和其他事件一样立即放弃，`test_hook_latency` 覆盖（连不上时的连接次数和普通工具相同）。例外：端口收了连接却不回包时，清单类工具会多等一次 0.5 秒的普通超时（其他事件也是各等各的）。源码安装时，新 hook 配没重启的旧诗音，清单要等诗音重启才更新。
- **D 退出码 2**。根因：来自 Python 解释器，`python <脚本>` 在脚本缺失时自己返回 2，脚本里的保护没机会跑。源码安装的配置改成 `python -I -c <引导代码> <脚本> <事件>`（`runpy.run_path`，`__file__` 和 `sys.argv` 与直接运行一致）；任何异常、非 0 的 `SystemExit` 都退出 0，stderr 一句 `Shion hook skipped: …`。测试按 exec 形式执行生成出来的配置。打包版是 `Shion.exe --hook`，没有同样的问题，配置不变、不用重连。顺带修：存档 `remote` 不是对象时 `run_hook` 会抛异常（打包版可能弹错误框），现在兜底返回 0。旧的源码形式判为 stale，会提示重新连接，重连前旧条目仍有老问题。单次 hook 耗时没有变慢（源码形式实测新 258～260ms、旧 264～281ms）。
- 测试（只跑相关文件，日志在 `build/v36-s3/*.log`，`--basetemp build/pytest-tmp/v36-s3`）：C 311、B 343、D 180 + 138、A 49 + 188（1 跳过），最终代码上补跑 hook 相关 360，全过。没跑全量。
- 截图：`build/v36-s3/chips/` 96 张（160 / 200 / 260 × 左右 × 5～8 个 × 气泡有 / 无，展开和收起），总览 `build/v36-s3/sheet_*.png` 12 张。没打开 PNG，用脚本核对了几何（重叠 0、气泡有 / 无时芯片几何不同 0）和气泡确实画出来了；版面由用户看。展开最多 7 行，所以 8 个和 7 个一样高。
- 没验：没在真 CC 里跑，也没用新打包版跑（S4）。
- 下一步：用户审 S3；之后 S4（收尾、打包）。

### 2026-12-02 3.6.0 S2：周报 + 文档（未推送，等审查）

- 代码提交 `7062c66`（`feature/v36`）。`treats` 的 id **没有**存进任何存档（`title_for()` 每次渲染实时算，只返回名字 / 评语 / 立绘），所以 id 不变；称号条件改成只看 `pats ≥ 50`，三语名字和评语按计划。
- 周报小块从 6 个变 5 个，宽度公式改成按个数均分（`chip_w = (1072 - (n-1)·gap) / n`），整行铺满不留空位；`COUNTERS` 去掉 `snacks`，示例数据去掉零食，三语删 `weekly_snacks` / `weekly_chip_snacks`。
- 旧周报存档：每天的 `snacks` 在读档时被 `clean_stats` 忽略（不报错），下次保存周报存档里就没有它了；顶层 `snacks` 仍原样透传。所以降级回 3.5.1 时这周周报的零食数会少，但不会坏档。S1 里“周报 `snacks` 还在”的断言因此改成“被忽略”。
- 文档：`docs/spec.md` 的对话菜单（首页 `1～N`）、内容接口（只剩 `talks.json`）、好感度来源和上限（33 → 23、4 级只剩专属台词记为已知限制）、存档兼容、内容包、截图入口、体力铁律、周报记录项和称号表、V3 锚点和姿态都改了；三语 README 的周报、对话、好感度三条改了。
- 测试：`test_weekly` 的称号文案、小块个数（5 个同行同序）、英文大写标签、`pats=49/50` 边界、三语文案都改或补；`test_no_snacks` 新增旧周报存档兼容。`test_no_snacks` `test_weekly` `test_lines` `test_level_lines` `test_dialogue` `test_affection` 共 `199 + 151` 条通过（`build/pytest-tmp/v36-s2/`）。`test_make_media` 没跑（整套 11 分钟，且不涉及周报内容）。
- 截图（`build/v36-s2/`）：`weekly.{zh,en,ja}.png`（1200×1500）、`dialogue.{zh,en,ja}.png`（510×456）。按 CLAUDE.md 我没打开 PNG，只核对了尺寸，版面由用户看。
- `docs/images` 里拍到零食块的图（**没重新生成**）：`weekly.zh.png`、`weekly.en.png`、`weekly.ja.png`（6 个小块里有零食）。其余图（hero.gif、menu-ai / menu-sessions、permission、side 等）不含对话面板，README 里没有对话面板的图。要重新生成请用 `tools/make_media.py`。
- 下一步：用户审 S2 和截图；之后 S3（小修 A～D，每条先在计划模式里报告根因）。

### 2026-12-02 3.6.0 S1：删掉喂零食（未推送，等审查）

- 分支 `feature/v36`（从 master `32e34fa`，主目录），代码提交 `b13c06f`。`docs/v36-plan.md` 不跟踪。
- 删了：零食页、`busy` 和“正在吃”提示；`snacks.json`（吃饱回应 `full_response` 就是 `snack_full`，没有别的台词）；`CrumbOverlay` / `Crumbs`；`state.eating`、`start_snack`、`cancel_snack`、`snack_limit` 和吃完结算；`start_chewing`、`chew` / `chewing`；`mouth_anchor`（只有碎屑和 `--panel eating` 在用，`head_anchor` 不动）及 `MOUTH_RIG`、`MOUTH_FRACTION`；`--panel snacks|eating`；bundle_smoke 的 snacks 截图项（换成 dialogue，自检总数是数出来的）；state 预览的“喂零食”按钮；三语 `dialogue_snacks`、`dialogue_eating`，以及用户补的 `dialogue_back`（返回按钮没了）。
- 对话首页从 1 开始编号，等级不够的照旧隐藏；0 键不再有用途。
- 存档兼容：版本仍是 5。顶层 `snacks` 读进来、原样写回，新代码不再改它，也不再跨日清零；`affection_daily` 不再有 `snack` 键，旧档里的会被丢掉（降级回 3.5.1 时它会补成 0，再用 `snacks.count` 回填，不会多领额度）；`affection.json` 删了 `snack`，配置里多一个 `snack` 键（任何内容）都忽略、不判失效。每天好感上限 33 → 23，阈值不动。
- 周报没动：`COUNTERS` 仍含 `snacks`，`weekly_snacks` / `weekly_chip_snacks`、`treats` 称号留给 S2；现在不再有新的零食计数产生，周报里这块会是 0，S2 删。
- 测试：相关 23 个文件，共 `926 passed`、5 跳过（`build/pytest-tmp/v36-s1/*.log`，没跑全量）；新增 `tests/test_no_snacks.py` 10 条（旧 v5 存档加载和写回、跨日无 `snack` 键、配置多一个 `snack` 键、首页从 1 编号）。
- 做完检查的 grep 剩余命中：`weekly.py:11, 185`、`weekly_ui.py:302`、三语 `weekly_snacks` / `weekly_chip_snacks`、`weekly_titles.json` 的 `treats`（都是 S2）；`state.py` 的 `snacks` 字段、读档、写档和一条兼容注释；`affection.py:79` 的兼容注释；`tools/v3_face_features.py:77` 的 “treating”（误报）。
- 下一步：用户审 S1；之后 S2（周报 + 文档）。

### 2026-12-02 诗音 3.5.1 · 已发布

- `origin/master` 从 `758d471` 快进到 `9dcf168`（含只在本地的 3.5.0 发布记录 `92bca47` 和 3.5.1 的 7 个提交），附注标签 `v3.5.1` 指向 `9dcf168`（标签作者 noreply）。只推了 `master` 和 `v3.5.1`，没推 `backup`。
- [Shion 3.5.1](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.5.1) 于 2026-12-02T04:32:01Z（UTC）发布，标为 Latest，正文是 `build/release-notes-3.5.1.md`（发布前用户只改了中文一处：“点一下就能关掉”）。附件 `Shion-3.5.1-win64.zip` 75,475,720 字节，GitHub 记录和重新下载算出的 SHA-256 都是 `920aaea22e1510623246452411c6b435bde9f3edd0a95792b16e5a8b27dbe16b`，与本地包一致。
- 推送前检查（范围 8 个提交，23 个文件）：身份全是 noreply，提交说明邮箱只有 `noreply@anthropic.com`；新增行里密钥、私钥、凭据赋值、邮箱、用户目录、手机号 / 证件号、本机用户名和机器名 0 命中（规则都用对照样例验过会命中）；新增二进制只有 `docs/images/typing.gif`（自己生成，无注释块，只有循环用的 NETSCAPE 扩展），在 `docs/images/` 的 CC BY-NC 范围内；最大文件 1.4 MB；已跟踪却被忽略的 0。ZIP：CRC 通过、417 项、含两份 LICENSE、没有意外文件、内容里本机名字 0 命中。
- 发布后核对：远端 `master` 与标签指向 `9dcf168`；仓库 PUBLIC、默认分支 `master`；远端 587 个文件与本地逐个一致，没有 raw、build、dist、reference；发布正文与草稿一致。
- 清空了 `build/pytest-tmp/`（删前扫描 7234 个目录、2377 个文件，reparse point 0 个、读不了的目录 0 个，扫描器先用对照目录验过；目录本身保留）。
- 没验的真机项：⏸ 芯片点击移除 / “全部清除”和三种语言各看一次悬停与台词（靠单元测试覆盖）；README 的 GIF 在 GitHub 页面上的播放待用户看。
- 下一步：本条发布记录只在本地，推不推等用户决定。后续候选：没做完的清单跨轮保留，下一轮不碰清单也显示 ⏸（审查第 2 条，用户决定 3.5.1 保持现状）；3.5.0 记录的“任务标签多时和气泡重叠”；3.4.0 审查第 6～10 条。

### 2026-12-02 3.5.1 · 已装到 Shion-dev，真机验收通过（未推送、未发布）

- 替换器第一次双击停在检查源包：`build/3.5.1/` 缺 `source-manifest.json`（我生成替换器时只跑了 `make_cmd.py`，没像 3.5.0 那样用 `replace_when_idle.py --write-manifest` 写清单；之前的临时目录演练又被运行中的聊天 MCP 进程挡住，没走到这一步）。补写后重新双击，`status.json` 为 `complete`、415 个文件，旧包保留为 `Shion-dev-before-3.5.1-20261202-122423-073321`，装着的 exe 版本 3.5.1。
- 验收由本会话开两个只读会话驱动，用户看诗音：① 3 项清单做完第 1 项就停下问问题 → 琥珀色 ⏸ `1/3`、新台词、悬停有“还剩 2 项”，用户确认“符合”；回答后做完 → 绿 ✓ `3/3`，用户确认“没问题”；② 没有清单的一轮 → 照旧绿 ✓，说“做完啦”，用户确认“没问题”。之后用户说“不用继续测了”：⏸ 芯片点击移除 / “全部清除”、三种语言各看一次悬停和台词这几项**没有单独验**，靠单元测试（点掉、清除、三语文案）覆盖。
- 踩坑：生成替换器要两步——`make_cmd.py --out build/<版本>/start_replacer.cmd`（`--out` 要文件路径，给目录会写出一个同名文件）和 `replace_when_idle.py --write-manifest --evidence build/<版本> --source dist/Shion`；以后合成一条命令或在打包收尾检查 `build/<版本>/` 里三个文件都在。
- 下一步：用户审发布说明 `build/release-notes-3.5.1.md`；推不推由用户决定。推之前按全局规范做推送前检查；推送后核对、合并 master、附注标签 `v3.5.1`、Release、清空 `build/pytest-tmp/`。

### 2026-12-02 3.5.1 S3：收尾、打包（未推送、未发布，等打包版真机验收）

- 版本号 3.5.1；spec 任务标签一节和 stop 事件行补了 ⏸ / `claude_stopped_unfinished`，三语 README 任务进度一条补了 ⏸ 的含义（`875216c`）。
- reviewer 审查 `master...HEAD`：没有必须修的。用户选“按建议处理”：补了 HIGH / V2 等级、诗音结束的轮次、超出 50 项的 wrap_up、MAX_DONE 淘汰、关掉联动的测试；GIF 末帧显式取第一帧（重生成后逐字节不变）（`f9aef43`）。第 1 条（下一轮前复用旧 done 行）核实不会发生：每个事件后都 `sync` → `snapshot`，`prompt` 已让会话进入工作并清掉 done 行。第 2 条（没做完的清单跨轮保留、下一轮不碰也显示 ⏸）用户选保持现状，写进发布说明的已知限制。
- 全量（在 `875216c`）：`1 failed, 3531 passed, 13 skipped`（1:01:29，`build/v351-s3/full.log`）。失败的是版本资源测试写死补丁号 0（3.5.0 也踩过），改成 `1 << 16` 后 `test_release` + `test_windowing` `51 passed`（`b2b00cb`）。审查补的测试在全量之后单独跑：`92 passed`。
- 打包：`tools/build.py` 159 项冒烟自检通过；`dist/Shion` 415 个文件、169,248,207 字节；`dist/Shion-3.5.1-win64.zip` 75,475,720 字节，SHA-256 `920aaea22e1510623246452411c6b435bde9f3edd0a95792b16e5a8b27dbe16b`。没做内存帧率实测（计划里定了不做）。
- 替换器 `build/3.5.1/start_replacer.cmd`（目标 `D:\desktop\tools\Shion-dev`，结尾 `pause`）。临时目录演练**没做成**：替换器检测到 Claude 桌面端启动的诗音聊天 MCP 进程（本会话在用），按设计拒绝替换，目标没改动；演练副本已删。踩坑：`make_cmd.py --out` 要给文件路径，给目录会写成一个同名文件。
- 发布说明 `build/release-notes-3.5.1.md`（英中日，含 SHA-256），**待用户审**。
- 下一步：用户审发布说明；退出诗音和 Claude 桌面端后双击替换器，按下面 3.5.1 验收清单验收。通过前不推送、不打标签、不发布。

### 2026-12-02 3.5.1 S2：README 打字 / 气泡 GIF（未推送）

- `tools/make_media.py` 加 `typing.gif`：真实窗口（`SnapshotScene`，rig 左侧 = 诗音在屏幕右半边、气泡在头左）挂正式 `WorkMotion`，按假时钟喂 Read → Edit → Bash → Stop；每帧窗口图 + `WorkBubble.draw` 画进带边距的画布，所有帧共用一个裁切框，最后 0.4 秒淡回第一帧。`validate_files` 的 GIF 时长按文件名查（`GIF_DURATIONS`），`TYPING_LIMIT` 1.5 MB；`write_gif` 加帧时长参数。
- 20 fps 时 1.83 MB 超限，改 12.5 fps（80 ms；GIF 时长以 10 ms 计，15 fps 除不尽）：7.6 秒、1,393,788 字节。Pillow 会把相同的连续帧合并，文件里实际 72 帧。种子 42 不出成功点头（短工具 25%），改 `TYPING_SEED = 1`：只在 Bash 结束时点头一次，生成时检查，不满足就报错。
- 两次生成 20 张逐字节相同；`test_make_media` `13 passed`（含整套两遍，11 分钟，子进程超时从 600 改 1200 秒）。
- 重新生成时 hero.gif、permission.*、weekly.* 和仓库里不一样（11/18 之后别的版本改过面板和周报，非本次），只新增 typing.gif，其他图没动。三语 README 的 TODO 换成 GIF（alt 和说明三语）。用户看过 GIF 后确认。
- 下一步：第 4、5 节（spec / README 补 ⏸、版本号 3.5.1、全量测试、reviewer、打包、发布说明）。

### 2026-12-02 3.5.1 S1：未完成清单的 ⏸ 和新台词（未推送）

- 分支 `feature/v351`（从 `92bca47`，主目录）。`docs/v351-plan.md` 不跟踪。
- 一轮结束（Stop）时会话有清单（task / plan 都算）且没做完：done 行多记 `unfinished`（Stop 那刻还剩几项，`_Row` / `TaskChip` 上的 int），status 仍是 `done`，移除、清除、排序、淘汰照旧；下一轮 `_cc_rows` 照常把 done 行拿掉。`note_cc_stop` 返回这个数；controller 传给 `state.claude_event(unfinished=...)`，说 `claude_stopped_unfinished`（三语各 4 条，HIGH，V2 等级 3，同 `claude_done`），计数和 done 表情不变。`ended_by_shion` 不变。
- 芯片：琥珀色 `#E0A050` 两条竖线，线宽 2.5 同 ✓。用户看截图后要求“往下一点、和前面的字平行”：上下沿改为对齐进度数字的紧包围盒（AlignVCenter 的基线 + `tightBoundingRect`，扣掉圆头半个线宽），实测和数字同高（266–275 对 267–275）。悬停在第一行后加 `task_board_unfinished`。`--chips progress` 给 tests 加了 1/3 的清单并展开芯片，另画 ⏸ 芯片的悬停。截图在 `build/v351-s1/`，用户确认颜色和大小。
- 测试：新增 `tests/test_task_unfinished.py`（18 条）；相关 10 个文件 `437 passed`（`build/v351-s1/pytest.log`），对齐修改后芯片三个文件 `78 passed`。没跑全量。
- 下一步：第 3 节 README 的打字 / 气泡 GIF（`tools/make_media.py` 加 `typing.gif`），生成后给用户看。

### 2026-12-01 诗音 3.5.0 · 已发布

- `origin/master` 从 `e5fabdf` 快进到 `758d471`，附注标签 `v3.5.0` 指向 `758d471`。只推了 `master` 和 `v3.5.0`，没推 `backup`。
- [Shion 3.5.0](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.5.0) 于 2026-12-01T13:06:12Z（UTC）发布，标为 Latest，正文是 `build/release-notes-3.5.0.md`。
- 附件 `Shion-3.5.0-win64.zip` 为 75,473,390 字节，GitHub 记录和重新下载算出的 SHA-256 都是 `2ffb6be71c7494213a9a53fc73b0ac0bf96cd56b5e8072bb48ef0c53b43b9600`，与本地包一致。打包代码 `e7e26a0`，之后到发布只改过本页。
- 发布后核对：远端分支和标签指向与本地一致，仓库 PUBLIC、默认分支 `master`，远端 585 个文件与本地逐个一致，没有 raw、build、dist、reference；发布正文与草稿一致。
- 清空了 `build/pytest-tmp/`（删前扫描 9141 个目录、2850 个文件，reparse point 0 个；目录本身保留）。踩坑：扫描脚本从 heredoc 里给根目录加长路径前缀时根目录读不进去，结果是“0 个文件、0 个链接”——有读不了的目录时扫描结果不能算通过。
- 下一步：本条发布记录只在本地，推不推等用户决定。后续候选见下面 S3 记录（✓ 与清单进度、任务标签与气泡重叠，3.5.1 再定）；README 里打字 / 气泡的 GIF 占位还空着。

### 2026-12-01 诗音 3.5.0 · 推送前检查通过，用户同意发布

- 打包版已装到 Shion-dev（`build/3.5.0/status.json`：`complete`，415 个文件，装着的 exe 与 `dist/Shion` 一致）。之后用户回复“推”，按验收通过处理；**验收清单没有逐条回报**。发布说明用户已审（只改一处日文空格）。
- 目标 `iLLyaaaaaa/shion`（PUBLIC，默认分支 `master`），`origin/master` 在 `e5fabdf`，本地只超前不落后；范围里含两条之前只在本地的提交（worktree 移除记录、pytest 临时目录规矩）。远端没有 `v3.5.0`。许可证和可见性不变；`backup` remote 不推。
- 检查（本机没有 gitleaks，用脚本，每类规则带对照样例）：身份全是 noreply，提交说明邮箱只有 `noreply@anthropic.com`；范围内新增行和提交说明里密钥、私钥、凭据赋值、邮箱、用户目录、手机号 / 证件号、本机用户名和机器名 0 命中；`HEAD` 树和 ZIP 内容里本机名字 0 命中；新增二进制只有 5 张素材 PNG，无文本 / EXIF 元数据，在 `assets/LICENSE`（CC BY-NC）范围内；已跟踪却被忽略的 0。打包代码 `e7e26a0` 之后只改过本页。

### 2026-12-01 3.5 S3：收尾、打包（未推送、未发布，等打包版真机验收）

- 分支 `feature/v35`。spec“工作小动作”一节补了打字和道具气泡（按代码写：`PROP_LINGER` 4.0、长工具道具不浮动、两侧基本镜像；打字只在抱电脑姿势上，气泡只要求显示 working 且不在姿势变体里）；三语 README 各加一条，后面留了 GIF 的注释占位；版本号 3.5.0。打包代码 `e7e26a0`。
- reviewer 审查 `master...HEAD`（含当时未提交的文档改动），7 条，用户按建议处理：修了 1（版本资源测试断言漏改）、2（等授权后很快完成的改文件工具看不到打字：授权结束时重新补最短打字时间）、4（授权后并行道具按名字序决定：改成按开始先后，同刻取后登记的）；spec 改了 5、6，7 记进已知局限；3（任务标签多时和气泡重叠）这版不修，记进 spec 已知局限。修复后没有再审一次。
- 审查之外，用户发现诗音显示 8/8 全打钩、桌面端清单停在第 4 步：收到 `wrap_up` 就把整张清单标完成（3.4.0 起）。模型中途结束一轮也会调它。改为清单里还有 `pending` 步骤时保持原样（只改 `shion/task_board.py`，hook 和存档不变）。已知局限：停在最后一步时中途收尾仍显示全部完成；没逐步推进时只显示部分完成。
- 测试：相关 6 个文件 250 过、1 跳过、1 失败（新用例没排除成功点头那几帧，改后该文件 `63 passed`）；之后全量 `3513 passed, 13 skipped, 2 warnings in 4112.06s (1:08:32)`，没有失败和 access violation（`build/v35-s3/full.log`）。
- 打包：159 项冒烟自检通过（含 `frozen-typing-and-prop-assets`，冻结自检走到打字帧和四个道具）；`arms_hold_up.png` 和 `props/` 四张图在包里；exe 版本资源 3.5.0。`dist/Shion` 415 个文件、169,246,141 字节；`dist/Shion-3.5.0-win64.zip` 75,473,390 字节 / 417 项，和 `dist/Shion` 逐文件一致、含两份 LICENSE，SHA-256 `2ffb6be71c7494213a9a53fc73b0ac0bf96cd56b5e8072bb48ef0c53b43b9600`。
- 替换器：`build/3.5.0/start_replacer.cmd`（目标是 3.4.0 用的同一个 Shion-dev 目录，结尾 `pause`，主目录有 `.venv`，没手改）。临时目录演练 `complete`、415 个文件。**没有对真实安装目录执行。**
- 实测（各跑一轮 5 分钟，依次跑；合成事件 259 个：一个改文件工具常开、每 10 秒换一个，同时每 3 秒轮换读 / 搜索 / 命令 / 联网；脚本和结果在 `build/v35-s3/perf/`）。对照是发布的 3.4.0 ZIP（SHA-256 开头 `20c20fe29eb5d212`）和标签 `v3.4.0` 的源码。三条线（内存涨 >20 MB、FPS 明显下降、CPU 超过两倍）都没超：

  | | 3.4.0 | 3.5.0 |
  |---|---|---|
  | 打包版 工作集采样最大 / 中位（MB） | 236.1 / 232.4 | 238.4 / 232.5 |
  | 打包版 进程峰值工作集（含启动，MB） | 262.0 | 262.8 |
  | 打包版 专用内存采样最大（MB） | 1666.8 | 1670.1 |
  | 打包版 CPU（单核%） | 16.34 | 18.25（1.12 倍） |
  | 源码 FPS（260 高、DPR 1.5） | 15.56 | 19.04 |
  | 源码 CPU（单核%） | 17.55 | 19.89（1.13 倍） |

  打包版没有帧率接口，FPS 是用对应版本源码开真实窗口测的。打包版两轮日志都收到全部事件、0 条 ERROR；打字帧和四个道具是在源码那轮里记到的。没单独跑 `v3_perf` 的场景矩阵和 `v3_mem` 分项（它们跑的是源码、离屏或手势场景，喂不了工具事件）。
- 发布说明草稿 `build/release-notes-3.5.0.md`（英中日，含 SHA-256），**待用户审**。
- 踩坑：成功点头有 25% 随机，断言“一直在打字”的用例要排除点头那几帧；日语界面“安静”档叫“おとなしい”。
- **后续候选（3.5.1 再定）**：任务芯片的 ✓ 只表示这一轮结束（`note_cc_stop`），和清单进度可能不一致（S2 反馈的“0/2 打钩”，和上面的 `wrap_up` 是两回事）。要不要结合清单进度，例如还有没完成的步骤时换一种标记；本次不改。另有审查第 3 条：任务标签避让不含道具气泡。
- 下一步：用户审发布说明；从托盘退出诗音（用了聊天联动还要退出 Claude 桌面端），在资源管理器里双击 `build/3.5.0/start_replacer.cmd`，按下面“未完成的人工验收清单”的 3.5.0 一节验收。通过前不推送、不打标签、不发布；发布收尾时清空 `build/pytest-tmp/`。

### 2026-12-01 3.5 S2：运行接入（未推送、未打包，开发版真机已验收）

- 分支 `feature/v35`。打字和气泡搬进正式模块：参数和 `PropTyping` 进 `shion/work_motion.py`，气泡几何和小窗在 `shion/work_overlay.py`（`ThinkingDots` → `WorkBubble`，窗口属性名仍叫 `_work_dots`）；`tools/v35_params.py` 已删，`tools/v35_preview.py` 改为引用正式模块。搬家后 5 张 GIF 与搬之前逐帧解码比较：帧数、每帧时长、像素全部一致（`build/v35-s2/gif-compare.log`），抬手帧走的是正式渲染器。之后按用户要求把三点放大 1.7 倍（`DOT_R` 3.4、`DOT_STEP` 18.7），只重渲了 `long-tool.gif`。
- 打字节奏用单独的随机序列，原有歪头 / 成功 / 哈欠的序列不变；原有 work_motion 测试原样通过。原型之外补的规则：等授权时收起道具气泡、授权后弹回；否决 / 中断的改文件工具立即停手；全部 Stop 时气泡淡出；超过 1 秒没采样就从现在重排按键。
- 渲染：`Settings.typing_up`（没有扩 `arms`，免得每处 `arms == "hold"` 的判断都要改）；抬手图第一次打字才读，两侧共用；`rest_cache` 和 `draw_key` 的键带这个标志。controller 只用 `parse_working` 取工具类别，不碰内容。
- 花饰规则：花饰一侧默认抬到花饰上方，默认位置高过屏幕可用区顶边时换到外侧低位。
- 打包：`V3_PNG_DIRS` 加了 `props`（原来会漏掉四张道具图）；`arms_hold_up.png` 在 `slices/`，本来就在清单里。取证脚本和冻结自检（`--self-check-v3`，`bundle_smoke` 要求对应检查项）都会走到打字和四个道具。源码下自检通过；**还没打包验证**。
- 截图：`--work-motion` 新增 `typing-up`、`prop-book/magnifier/terminal/telescope`、`prop-top`、`think-prop`，新增 `--snapshot-bg white|dark`；两种底色 × 两侧 × 8 场景在 `build/v35-s2/snap/`。
- 气泡样式用户看过几轮参考图后选了 C1：线宽 3.0（260 基准）、玫瑰棕 `#A96F6E`、不加阴影。同时要求气泡不压头发：原来两侧最小的小泡泡都压进了头发 / 呆毛约 3.5～5 单位（S1 的自检只查了花饰）。现在按整个人物轮廓（歪头 ±6°、下沉 / 点头到 19、呆毛 ±4° 的并集）重新定位：小泡泡改方向、略收小、彼此留缝，大气泡只有花饰上方那个位置上移 2（(60,−10)）。`test_work_overlay` 的花饰检查换成整轮廓检查（描边外缘离人物 ≥ 3），另加描边不粘连的检查。
- C1 改完后：四个 work_motion / overlay 测试文件一起跑 152 过、1 失败（旧用例假设小泡泡朝头顶点排列），改成以头部中心为参照后 `test_work_overlay` `25 passed`。预览工具重渲 5 张 GIF，花饰和出屏自检通过；截图矩阵已重出。
- 测试：新增 `tests/test_work_overlay.py`，另三个 work_motion 测试文件加了用例；这四个文件 150 条中 149 条通过，1 条是新用例里写错了方法名，改后新增的运行接入用例 `6 passed`。相关旧测试（含打包清单取证）`812 passed, 3 skipped in 1335.66s`（`build/v35-s2/pytest.log`）。没跑全量。
- 踩坑：`pytest --basetemp` 的父目录要先建好（`build/pytest-tmp/v35-s2/`）。气泡年龄每帧都在变，窗口判断“在动”时要把气泡字段排除掉，否则气泡停着也一直快帧。
- 开发版真机反馈后修改：① 连续读文件气泡反复重弹——实测三次 Read 开始时间隔 2.6～3.1 秒，`PROP_LINGER` 1.5 → 4.0（打字、Stop、等授权仍立即收起；超过 4 秒仍会重弹）；② 长工具的道具浮动太小看不清，删掉（嘟嘴、不叠三点保留）；③ 屏幕左边的气泡改成另一侧的镜像：圆心 (102,32)、尾巴 100°（另一侧 (98,32)、108°），花饰上方和低位两套规则删除。C1 的颜色线宽不变。
- 修改后：四个 work_motion / overlay 文件一起跑 152 过、2 失败（都是测试里写死的数字：左右差值上限、按 1.5 秒写死的时刻），改后 `test_work_overlay` + `test_work_motion` `83 passed`。预览工具重渲和自检通过（两侧到花饰最小间距 89.08 / 4.9），截图矩阵重出。之前的 812 条相关旧测试没有在 C1 和本次修改后重跑。
- 反馈里的“任务芯片 0/2 打钩”：✓ 只表示这一轮结束（`task_board.note_cc_stop`），不看清单进度；那次子代理在后台跑，主会话先结束了。3.4.0 起如此，本次**没改**。桌面端子代理默认放后台，所以真机上很难看到三个点，靠单元测试和 `thinking` 截图覆盖。
- **S2 验收通过**：用户在开发版上重测连续读文件、超过 20 秒、屏幕左右两侧，回复“重测没问题”。完整的真机验收清单（见 v35-plan S3）仍按 S3 用打包版做。
- 下一步：另开会话做 S3（spec / 三语 README、版本号 3.5.0、reviewer 审查、全量测试、打包与 bundle_smoke、内存帧率实测（跑之前先问用户）、发布说明草稿）。C1 和反馈修改之后，那批相关旧测试没重跑过，靠 S3 全量覆盖。

### 2026-12-01 3.5 S1：素材和 GIF 原型（只动 tools/ 和 assets/，未推送，等用户看 GIF）

- 分支 `feature/v35`。没改 `shion/`、`hooks/`、`v3proto/`、`tests/`。
- **改了计划**：`arms_hold_up` 不进 `rig.json` 的 `parts`，写在 `hold.typing_up`（`file` / `replaces: arms_hold` / 来源 / 缩放）。现有 `Rig` 会一启动读入并在 `active()` 里画出所有非 `arms_hold` 的 part，放进 `parts` 会让诗音一直叠着抬手的手、`test_v3_hold` 也会挂。S2 在渲染器里懒加载 `rig.data["hold"]["typing_up"]`；左右两侧读同一个 `rig.json`。
- `tools/v3_typing.py build`：Gemini 抬手图 ×1.2169 对到原图坐标系，只在手部框里取差异遮罩（阈值 + 开运算 + 羽化），按遮罩外环校色（偏差很小，均值差 1.8）；合成图用存档的 `hold.affine` 变到 rig 画布，走 `v3_hold.hold_block`，按 `arms_hold` 固定框（288,686，543×291）裁出。只在遮罩变到 rig 坐标再膨胀 12 像素的区域 R 里用新结果，R 外直接是现有 `arms_hold.png` 的像素。
- 复用而不复制：`v3_replace_expressions.align_head` 末尾的重采样提成 `warp_affine`；`v3_hold.build` 中间一段提成 `hold_block`；`work_motion_preview.Preview` 加了 `viewport` / `foot` 参数和 `renderer_for` / `decorate` 两个钩子（默认行为不变）。重跑 `v3_hold build` 后 `arms_hold.png`、`rig.json` 逐字节不变。
- `tools/v3_props.py build`：2×2 绿底道具表切出书 / 放大镜 / 终端 / 望远镜（阅读顺序，看过一张缩小对照图确认），只把和格子边缘相连的绿色当背景（终端上的绿色圆点保留），边缘带去溢色、收缩 1 像素，预乘后缩到长边 192，存 `assets/sprites/v3/props/`（四张合计约 150 KB）。
- `tools/v35_params.py`：打字和气泡的全部参数（S2 原样搬进 `work_motion.py` / `work_overlay.py` 后删掉此文件）。`tools/v35_preview.py`：调度原型 `PropTyping`（立即出现 / 最短停留 1.2 / 续接 1.5 / 直接换道具 / 开始打字收起残留 / 打字至少 1.2～2.0 秒、按键预排）、两侧气泡几何、GIF 和自检。
- 气泡位置（260 基准、头顶中心为原点）：没有花饰的一侧圆心 (98,32)；花饰一侧默认抬到花饰上方 (60,−8)，**人物被推到屏幕最上沿时放不下**，换到花饰外侧低位 (126,34)。S2 照这条规则实现。
- 自检（`build/v35-s1/checks.log`）：R 外与 `arms_hold` 不同的像素 0、R 边界最大通道差 1；道具半透明像素中偏绿 0～4 个；5 张 GIF 压花饰帧 0、出画布 0；头姿全范围扫描最小间距：远侧 71、花饰上方 13、花饰外侧低位 4.4（要求 ≥ 2）；四种大小在屏幕最上沿都放得下（花饰一侧用低位）。
- 测试：`test_v3_hold` / `test_v3_slice` / `test_work_motion_render` / `test_v3_proto` / `test_v3_mirror` / `test_v3_state_pose`：`116 passed in 75.23s`（`build/v35-s1/pytest.log`）。没跑全量，没加测试。
- GIF：`build/v35-s1/typing.gif`、`props-left.gif`、`props-right.gif`、`long-tool.gif`、`mixed.gif`；另有 `arms-compare.png`、`arms-flicker.gif`、`props-preview.png`（白 / 深 / 发色底）。
- 踩坑：调度原型最初只在采样时收起气泡，预热工具的残留气泡会被拖到下一个事件——收起逻辑要在事件和采样两处都先跑（S2 同样注意）。预热结束太早时片段开头会先歪头，GIF 里预热改到 −2 秒结束。`pytest --basetemp` 的父目录 `build/pytest-tmp` 不存在时所有用例 setup 报错，先建目录。
- 用户看 GIF 后反馈“打字节奏慢一点”：`KEY_PERIOD` 从 0.125～0.167 秒（约 6～8 次/秒）改成 0.18～0.25 秒（约 4～5.5 次/秒），其他参数不变；重渲了 `typing.gif`、`mixed.gif`，自检照旧通过。
- 用户再次反馈“再慢点”：`KEY_PERIOD` 改成 0.25～0.33 秒（约 3～4 次/秒）；重渲 `typing.gif`、`mixed.gif`，自检照旧通过。
- 下一步：用户看 GIF，按反馈改参数或素材；满意后进 S2（运行接入）。连续跑命令时气泡反复弹的问题也看 GIF 再定。

### 2026-12-01 3.5 S0：工具时长探针（只加探针和报告，未推送）

- 分支 `feature/v35`（主目录，不用 worktree）；`docs/v35-plan.md` 保持不跟踪。只加了 `tools/probe_tool_timing.py` 和报告 [tool-timing-probe.md](experiments/tool-timing-probe.md)，没改 `shion/`、`hooks/`；没有加测试、没跑全量（用临时目录里的合成记录自测过配对、排除、交叠、隐私）。原始汇总在 `build/probe-tool-timing/`。
- 结果（自动放行的 14048 次；授权未知占 5.6%）：不和别的调用交叠时，Read 中位数 0.07 秒、84% 不到 1 秒；Edit + Write 中位数 0.85 秒、98% 不到 2 秒；搜索中位数 0.96 秒；Bash/PowerShell 2.3 秒。同类连续读文件 85% 在 2 秒内接上；连续跑命令间隔中位数约 6 秒。与诗音有关的工具名都在现有 `TOOL_KIND` 里，不用改 hook。终端无样本（用户决定不补）。
- 建议（待用户定）：① 立即出现、最短停留 1.2 秒、工具结束后续接约 1.5 秒，气泡还在时换类别直接换道具；② 每次改文件至少打 1.2～2.0 秒。
- 踩坑：记录里成批发出的调用时长含排队（Edit 合并中位数 3.85 秒，独立的 0.97 秒），所以另加了“独立调用”表。记录时长是间接测量，没有用 hook 实测核对。
- 下一步：用户定 ① ②，然后做 S1（素材和 GIF 原型）。
- 同日 ① ② 已定（按建议，另加：开始打字时若没有道具类工具在跑，残留气泡立刻收起；连续跑命令反复弹先不处理，看 S1 GIF）。参数写在 `docs/v35-plan.md`（不跟踪）。下一步：另开会话做 S1。

### 2026-12-01 移除 shion-v34 worktree

- 扫描 `shion-v34`（不跟进链接）：reparse point 0 个（S1～S4 临时建的 `.venv` junction 当时用完就解除了），没有需要解除的。扫描和移除之间又扫了一次，仍是 0。移除前确认：工作区干净；用户级 CC 配置、聊天联动备份、开机自启和运行中的进程都没有指向它；装着的诗音在独立目录。
- `git worktree remove`（没加 `--force`）报 `failed to delete ... Permission denied`，退出码 255：目录内容已删空、git 里的登记已清除（`git worktree list` 只剩主目录），只剩**空文件夹** `D:\desktop\work\shion-v34`。非递归删除这个空目录提示“被另一个进程占用”，很可能是以它为工作目录的这个会话；没有强删、没结束进程。关掉（归档）该会话后手动删掉即可。
- 主仓库 `.venv` 前后一致：80002 个文件、8,710,038,574 字节，里面 0 个 reparse point，依赖能导入、pytest 能启动。扫描时 `.venv\preview-run\phase1-acl` 下有一些早先权限测试留下的无权限目录，前后都跳过。
- 分支 `feature/v34` 保留（`e5fabdf`）；标签和远端未动。
- 被忽略的内容随移除删除。删之前复制到主目录 `build/3.4.0-evidence/`（106 个文件，逐个核对 SHA-256）：两次打包和替换记录（`3.4.0`、`3.4.0-hover`，里面有旧安装备份的位置）、`v34-s1`～`s4` 日志与截图、`bundle-check`、`probe-task-events`、打包报告和日志、`Shion-3.4.0-win64.zip`。没留 `build/pyinstaller`、解包目录 `dist/Shion` 和发布后重新下载的那份 ZIP。发布说明在主目录 `build/release-notes-3.4.0.md`。证据里的 `start_replacer.cmd` 指向已删除的 `dist/Shion`，**不能再双击使用**。
- 下一步：删掉空文件夹。本条记录只在本地，未推送。

### 2026-11-30 诗音 3.4.0 · 已发布

- 用户确认后发布。`origin/master` 从 `d6be39a` 快进到 `711c935`（23 个提交），附注标签 `v3.4.0` 指向 `711c935`。只推了 `master` 和 `v3.4.0`，没推 `backup`。
- [Shion 3.4.0](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.4.0) 于 2026-11-30T13:58:22Z（UTC）发布，标为 Latest，正文是 `build/release-notes-3.4.0.md`（英中日，含 SHA-256）。
- 附件 `Shion-3.4.0-win64.zip` 为 75,151,154 字节，GitHub 记录和重新下载算出的 SHA-256 都是 `20c20fe29eb5d21290c4edeb22a135eca5a7e5368eae5409ab0e72053cbd843c`，与本地包一致。打包代码 `68e91e5`，之后到发布只改过文档。发版前按用户决定没有重跑全量（最后一次全量在 `f40db07`，之后改过 3 条旧测试并修了悬停，只跑相关测试）。
- 发布后核对：远端分支和标签指向与本地一致，仓库 PUBLIC、默认分支 `master`，远端 574 个文件与本地逐个一致，没有 raw、build、dist；发布正文与草稿只差末尾一个空行。
- 合并前把主目录没跟踪的 `docs/v34-plan.md` 旧稿移到主目录 `build/v34-plan.untracked-draft.md`（没删除）；发布说明也复制到了主目录 `build/`。其他没跟踪的文件没动。
- 下一步：本条发布记录只在本地，推不推等用户决定。之后可以移除 `shion-v34` worktree（先扫描并解除 reparse point；`build/`、`dist/` 随之删除，要保留的证据先复制出来）。后续候选：3.4.0 审查第 6～10 条；验收时一次未能复现的“关掉隐私模式后旧标题回来”（用户后来确认和重测一样，再出现要截图）；替换器不支持“仓库没有 `.venv`”；3.3.x 记录的其余候选。

### 2026-11-30 诗音 3.4.0 · 发布前检查通过，等用户确认发布（未推送）

- 目标 `iLLyaaaaaa/shion`（PUBLIC，默认分支 `master`）；`origin/master` 在 `d6be39a`，本地只超前不落后（检查时范围 21 个提交，加本条记录共 22 个）；远端和本地都没有 `v3.4.0`。许可证和可见性不变。另有 `backup` remote，本次不推。
- 身份：Author / Committer 全是 noreply；提交说明里的邮箱只有 `noreply@anthropic.com`。
- 历史文件 40 个，全是源码、测试、文档、三语台词；范围内二进制 0、媒体 / 字体 / 构建产物 0、最大单个文件约 309 KB（本页）、已跟踪却被忽略的 0。
- 秘密和个人信息：本机没有 gitleaks，用正则扫了 6600 行新增（Key / Token / 私钥 / 凭据赋值 / 邮箱 / 用户目录 / 手机号与证件号）0 命中；本机用户名和机器名在新增行、提交说明、`HEAD` 树里 0 命中。正则认不出真实姓名这类自由文本。新增行里唯一的盘符路径是 3.3.0 的旧记录，远端已有。踩坑：Bash 里用 `grep` 查提交说明时崩溃、查路径时没搜到东西，空结果不能算通过，改用 Python 加对照项重查。
- 安装包：`Shion-3.4.0-win64.zip` 75,151,154 字节 / 412 项，SHA-256 `20c20fe29eb5d21290c4edeb22a135eca5a7e5368eae5409ab0e72053cbd843c`；和 `dist/Shion` 逐文件一致，含两份 LICENSE，没有意外文件，文件内容里没有本机名字；装着的 exe 与包内一致。打包代码 `68e91e5` 之后只改了本页。
- 发布说明 `build/release-notes-3.4.0.md`：三语章节齐全，SHA-256 对得上，没有邮箱、本机名字和盘符路径。
- 用户决定（同日）：只补 README，**发版前不重跑全量**。三语 README 各加三条：连接体检、标签上的任务进度、隐私一节里任务标题和子代理事件的处理。`test_release` / `test_windowing` / `test_packaging`：`63 passed, 1 skipped`。README 不在安装包里，ZIP 和 SHA-256 不变。
- 待用户决定：主目录有一份没跟踪的 `docs/v34-plan.md` 旧稿（比分支里的少 S0 调整），会挡住合并，需要先挪开。
- 下一步：用户决定旧稿怎么挪、审阅发布说明并确认后，主目录快进 `master`、打附注标签 `v3.4.0`、推 `master` 和标签、建 Release 传 ZIP、推送后核验。

### 2026-11-30 诗音 3.4.0-S4 · 验收中发现悬停提示弹不出来，修复并重新打包（未推送、未发布，待继续验收）

- 用户用第一版 3.4.0 验收：替换记录 complete，装的是 3.4.0；本会话用桌面端清单演示，用户截图确认芯片显示当前任务标题和 `1/5`（末尾省略是固定宽度下的正常截断）。随后发现**悬停完全没反应**。
- 原因：Qt 默认只在控件所在窗口链里有激活窗口时才发 ToolTip；任务芯片从不激活又没设 `WA_AlwaysShowToolTips`。**3.1.0 加芯片时就缺**。原有测试直接 `sendEvent(QHelpEvent)`、截图里的悬停框是手画的，都绕过了这层判断；3.2.0 清单里的“标签悬停”一直没验。
- 排查全部不抢焦点的窗口（真实 Windows 后端、`WA_DontShowOnScreen`、不动真实鼠标）：任务芯片、暂停标签、多会话检查点面板的行名都弹不出来；右键菜单能弹（Qt 把弹出菜单当激活窗口）；授权 / 连接 / 体检 / 对话面板没有悬停提示；托盘是系统原生提示。
- 修复（`68e91e5`）：三处加 `WA_AlwaysShowToolTips`；spec 写明新增这类窗口要照做。新增 `tests/test_hover_tooltips.py`（3 条）：让另一个窗口处于激活状态，只模拟鼠标移动，让 Qt 自己弹框。加属性前 3 条失败；逐个去掉属性，每次只有对应那条失败（`build/v34-s4/hover-mutation.log`）。离屏平台会把刚显示的窗口自动设为激活，所以测试里要先激活一个无关窗口。
- 相关 14 个测试文件：`1 failed, 456 passed, 1 skipped in 369.98s (0:06:09)`（`build/v34-s4/hover-related.log`）。失败的 `test_pause_badge::test_install_writes_status_in_save_language` 临时建 `.venv` junction 单独重跑：`1 passed in 1.64s`，junction 已解除。按用户要求没跑全量。
- 重新打包（代码 `68e91e5`）：158 项自检通过；`dist/Shion` 410 个文件、168,924,901 字节；`dist/Shion-3.4.0-win64.zip` 75,151,154 字节 / 412 项，SHA-256 `20c20fe29eb5d21290c4edeb22a135eca5a7e5368eae5409ab0e72053cbd843c`。**上一包（`04d73def…`）作废。**
- 新替换命令 `build/3.4.0-hover/start_replacer.cmd`（同样手工改用主目录 `.venv` 的 Python），临时目录演练 `complete`、410 个文件。旧的 `build/3.4.0/start_replacer.cmd` 改名为 `.obsolete`。没对真实安装目录执行。
- 发布说明三语各加“修复”一条，SHA-256 已换。
- 另记（没改）：检查点面板重建的瞬间高度偏小，事件处理完恢复正常，不会像体检面板那样塌住。
- 下一步：真机验收已通过（见“未完成的人工验收清单”3.4.0 一节）。发布（推送前检查 → 用户确认 → 合并 `master`、打 `v3.4.0`、推送、建 Release）等用户发话；目前未推送。发布说明在被忽略的 `build/release-notes-3.4.0.md`，移除 worktree 前要复制出来。

### 2026-11-30 诗音 3.4.0-S4 · 收尾：审查修复、全量测试、本地打包（分支 `feature/v34`，未推送、未发布，待真机验收）

- S3 用户审过（ℹ️ 分级、每次启动跑一次且不加存档字段都同意）。先改一处（`6e70639`）：Claude Code 没连好时，“最近事件”行改说要先连接。
- 打包前发现 `feature/v34` 缺 `master` 上 4 个提交，其中 `1b74469` 修的是替换器 cmd 可能跳过确认。已把 `master` 合进来（`dd292c8`），只有 `progress.md` 冲突，两边记录都保留。
- `reviewer` 审查 `master...HEAD`：没有必须修；四个重点（新 hook 永不阻断、标题隐私、stale 重连、体检不自动写配置）主结论通过（打包版 `--hook` 入口、隐私、面板只读主要靠读代码）。建议修 5 条、小问题 5 条。
- **复现审查结果时另外发现一个必须修的问题（S3 引入）**：体检面板在显示状态下重画（重新检查、开关按钮、切语言）后从 260 像素塌到 76，各行叠在一起；真实 Windows 绘制后端也能复现。原因：新控件还没 show，算高度时被漏掉。S3 只看了首次打开的截图、测试没查几何，审查也没发现。
- 用户决定塌版和审查第 1～5 条都修（`0631dcb`）：
  - 塌版：重画时新控件先 `show()` 再定高。回归测试查行高、不重叠、面板高度；去掉修复后三语都失败。
  - 1：CLI 任务全删掉后丢掉清单，不留 `0/0`。
  - 2：`ConnectionStatus.reason == "conflict"`（statusLine 或安装记录被改过）时不给一键重连，面板只说明办法（先断开并移除配置再连接）+「知道了」；菜单不出「重新连接」，体检行无按钮。测试确认照办法做可行、用户状态栏保留。新截图场景 `--panel connection-conflict`，三语看过。
  - 3：体检面板重画后 0.6 秒内行内按钮无效；从体检打开的连接面板同样 0.6 秒内「连接」无效。没做真机双击实测。
  - 4：移除连接成功后撤掉排队中 / 开着的连接提示；首次引导还没选的记为 later。
  - 5：开着的体检面板跟随重连、移除、开机自启刷新；两个面板不同时显示。
  - 相关 15 个测试文件：`1 failed, 644 passed in 396.38s (0:06:36)`；失败的 `test_permission_routes_reject_web_origin` 是 `WinError 10053`（本地连接被中止），单独重跑通过。
- 版本号 3.4.0（`f40db07`）。
- 全量 pytest（`PYTHONUTF8=1`，`-X faulthandler`，worktree 临时 `.venv` junction，跑完自动解除，代码 `f40db07`，日志 `build/v34-s4/pytest-full.log`）汇总原文：

  ```
  FAILED tests/test_scheduler_review.py::test_disabled_matches_a55825f_menu_status_and_counts[zh]
  FAILED tests/test_scheduler_review.py::test_disabled_matches_a55825f_menu_status_and_counts[en]
  FAILED tests/test_scheduler_review.py::test_disabled_matches_a55825f_menu_status_and_counts[ja]
  3 failed, 3423 passed, 18 skipped, 2 warnings in 5569.52s (1:32:49)
  ```

  3 条是旧菜单快照没排除 S3 新增的「连接体检」项（S3 没跑这个文件）。只改测试（`e1d19c8`）：排除新项后菜单哈希与旧快照一致，该文件 `29 passed in 26.57s`（`build/v34-s4/scheduler-review.log`）。改后没有再跑一次全量。这次没有出现 access violation；3.3.1 记过的 `test_statusline_timeout_ends_the_whole_process_tree` 这次没失败。之前两轮全量分别在开跑不久和 21% 处主动停掉（先是为了合并 master，后是为了先修问题），结果不用。
- 打包（主目录 `.venv` 的 Python，不带 `PYTHONUTF8`，代码 `e1d19c8`）：158 项自检通过（含首次实跑的任务事件只观察、老配置升级重连检查）；`dist/Shion` 410 个文件、168,924,864 字节，exe 版本资源 3.4.0；`dist/Shion-3.4.0-win64.zip` 75,148,798 字节 / 412 项，SHA-256 `04d73def750049bfc7fa4c96158e873b02e58b82e4328bbb8cb1bc27e612b730`。打包版 exe 画体检面板正常。
- 替换器：`build/3.4.0/source-manifest.json`（410 个哈希）和 `build/3.4.0/start_replacer.cmd`。**worktree 没有 `.venv`，生成的 cmd 手工改成用主目录 `.venv` 的 Python**（只改 `build/` 里这一份，保持纯 ASCII + CRLF；模板没动）。临时目录里用这次的包演练过替换（假旧包、假存档、不查进程）：`complete`，410 个文件。回滚靠 `tests/test_replacer.py`，没另外演练。**没有对真实安装目录执行**（现装 3.3.1）。**移除本 worktree 前要先完成替换。**
- 发布说明草稿 `build/release-notes-3.4.0.md`（英中日，照 3.3.1 格式，含 SHA-256）。在被忽略的 `build/` 里，移除 worktree 前要复制出来。
- 审查第 6～10 条没修，后续候选：6 体检提示被别的气泡盖住后点诗音仍可能打开体检；7 检查点结束轮次 / 超时时清单变化丢失；8 `update_plan` 同时带 `items` 和推进指令时推进被忽略（符合计划）；9 `tool_input` 含孤立代理字符时那次 `tool_done` 整个跳过（原有代码）；10 仅源码安装：`.venv` 在而 hook 脚本缺失时退出码 2，会阻断任务事件。另：`build.py` 之外的替换器对“仓库没有 .venv”没有支持。
- 下一步：用户按下面“未完成的人工验收清单”的 3.4.0 一节做真机验收。通过前不推送、不打标签、不发布。

### 2026-11-30 诗音 3.4.0-S3 · 连接体检（分支 `feature/v34`，未推送，待用户审）

- 依据 `docs/v34-plan.md` S3。用户说计划已够细，直接实现，没出计划模式方案。
- `shion/health.py`（纯逻辑）：`HealthInputs` → `run_checks()` 七项，固定顺序：Claude Code 连接、最近一次收到 CC 事件、聊天联动、ChatGPT 观察（只在已安装或记录读不了时出现）、本机端口、体力数据、开机自启。等级 ✅ / ℹ️ / ⚠️ / ❌；**ℹ️ 不算问题**（从没收到事件、聊天未配置、体力还没送来、自启关着），这样刚连上时自动体检不会误报。"多久以前"沿用 7 天额度的规则（5 分钟内"刚刚"，分钟 / 48 小时内小时 / 天）。
- `shion/health_ui.py`：`HealthPanel`，风格同 `ConnectionPanel`（无边框、置顶、不抢焦点、按钮只认鼠标），底部「重新检查」「关闭」。行内按钮列宽取最宽按钮，没按钮的行文字跨两列。
- `shion/controller.py`：右键「AI 连接」子菜单末尾加「连接体检」；打开、重新检查、切语言都现场检查一次。采集只读：`connection.inspect()`、`startup.inspect()`（注册表只读）、`chatgpt.connection_state()` 和观察端线程是否活着、本进程 `ShionServer` 线程是否活着 + `start_linked` 结果（`app.py` 把 `server` / `link_status` / `port` 交给 controller），**不发任何请求**。最近事件、聊天调用、体力数据时间只在内存（体力数据没收到时退回存档里已有的 `seven_day_last.at`）。
- 按钮只走现有代码：未连接 →「连接」打开现有连接说明面板（先说明要改哪个文件），选完回到体检面板；stale / error →「重新连接」调 `reconnect()`；聊天 →「连接聊天」调 `manage_desktop_chat()`（会弹文件框，所以先把体检面板让开）；自启 → `set_startup()`。授权面板弹出时体检面板让开；退出、销毁时一起收。
- 自动体检：**本次启动第一次**连接成功（引导、菜单连接、重新连接、体检面板里连接都算）后跑一次；全部正常不出声；有 ⚠️ / ❌ 时等当前气泡说完再说"连接体检发现 n 项……点我打开"（遵守静音），这句气泡显示期间点诗音打开面板。从体检面板点的连接不再额外说这句（面板已经开着）。没有加存档字段。
- 三语文案 28 个 `health_*` 键；zh 自启按钮用"关掉"，避免和底部"关闭"重名（截图自查时发现）。
- 截图：`python -m shion --snapshot x.png --panel health-ok|health-warn|health-error [--lang en|ja]`，用合成数据，不读本机配置。三语 × 三种都看过，在 `build/v34-s3/`，不提交。自查时修了一处：行内按钮在加进面板前量宽度，样式表还没生效，文字被按钮压住，改成先挂到面板上再量。
- `docs/spec.md` 加"连接体检（v3.4）"一节。
- 测试：新增 `tests/test_health.py`（38 条）：每项各状态的等级和按钮、三语文案无残留占位、打开和重新检查不写任何文件和注册表、四种按钮各走现有代码、首次连接成功后有问题才说并能点开、只自动一次。
- 改了两处旧菜单基线：`test_controller::test_menu_contents`、`test_menu_layout` 的「AI 连接」子菜单多了"连接体检"。另外 `test_menu_layout` 有 4 条**在 S2 的 HEAD 上就失败**（用 `git archive HEAD` 的干净副本确认过）：S1 在 stale 时加了"重新连接"菜单项，但没更新这两处基线（S1 当时没跑这个文件）。这次一起改了，只改测试。
- 相关文件（`test_health`、`test_connection_ui`、`test_reconnect_ui`、`test_lines`、`test_controller`、`test_menu_layout`、`test_connection_config`、`test_startup`、`test_chatgpt_ui`）一起跑（`PYTHONUTF8=1`，主目录 `.venv` 的 Python，日志 `build/v34-s3/related.log`）：`2 failed, 289 passed in 111.41s`。2 条失败（`test_connection_ui::test_menu_startup_toggle_repair_and_error`、`::test_source_startup_command_runs_from_unrelated_workdir`）是 worktree 没有 `.venv` 的已知项；临时建 `.venv` junction 只重跑这 2 条：`2 passed in 8.59s`（`build/v34-s3/rerun-with-venv.log`），junction 随后已解除（只删链接，目标还在）。没跑全仓。
- 踩坑：又一次在 Bash 里留了没有输入源的 `cat > 文件`，整条命令挂住（2026-11-27 记过同一个坑），停掉后改用 Write 写补丁脚本；误建在临时目录上层的空文件已删。
- 未完成人工验收（S4 统一，`docs/v34-plan.md` S4 第 7 条）：真机打开体检，各项显示正确；故意断开连接后显示 ❌，点按钮能修好；改坏开机自启路径后显示 ⚠️，点修复。
- 下一步：用户审 S3（已审过，通过）。

### 2026-11-30 诗音 3.4.0-S2 · 任务进度芯片（方案 A）（分支 `feature/v34`，未推送，待用户审）

- 依据 `docs/v34-plan.md` S2（含 S0 调整），计划模式方案用户已批准；批准时加了两条：tool_done 附带的 `task` 不管事件后来怎么改写都要应用（否则桌面端 `advance` 会永久错一格）；打开隐私模式时真的清掉标题。
- `shion/task_board.py`：每个 CC 会话一份只在内存的清单（`_TaskList`），来源 `task`（CLI，按 `task_id`）或 `plan`（桌面端，按序号），后到的来源覆盖先到的。TaskCompleted 和 TaskUpdate(completed) 都走 `note_task_update`，按 ID 幂等，所以终端里同一项完成两次只算一次；不认识的 ID 忽略，`deleted` 移除，`in_progress` 定当前任务。全部完成后再来 TaskCreated 是新清单；新一轮 prompt 丢掉已全部完成的清单（用户同意）。`plan`：`items` 整张替换，`done` → `start` → `advance` → `wrap` 依次应用，越界或没有 plan 清单时忽略；`more` 只计数。标题上限 50 项（task 来源再多只记 ID，最多 1000）；最多 32 个会话的清单，按最近更新淘汰；CC 联动关闭时 `forget_all`。子代理只记见过 Start 且类型非空的，孤立 Stop 忽略，Stop（会话结束）清掉。
- `TaskChip` 新增 `progress` / `plan_header` / `plan_items` / `plan_more` / `subagents`，默认值使没有清单的会话与 3.3 逐字段相同（有测试）。有清单且当前任务有标题时 `name` = 标题，并且**第一行不再加"在做什么 · "前缀**（否则工作中永远看不到标题；在做什么仍在悬停里）——这是截图自查时发现后改的，请审。
- `shion/task_chips.py`：进度右对齐画在状态点左边 6 像素（普通 `#B8A99A`，等待 `#8A6A3A`），标题宽度相应减掉，仍右侧省略；芯片宽度、行高、排布、换边不变（有测试比对加进度前后的几何）。悬停抽成 `tooltip_html()`：表头 `文件夹名 · 任务 2/5`、✓/▶/○ 最多 12 项、"……还有 n 项"、"子代理 ×n"（没有清单的会话也显示，用户同意），然后是原有内容；全部走 HTML 转义；没有清单和子代理时与 3.3 的 HTML 逐字相同。隐私模式只有表头数字，没有逐项标题。
- `shion/controller.py`：4 个任务事件喂给 board 后刷新芯片，日志仍只记类型和会话（有测试确认日志里没有标题）；`meta["task"]` 在 `handle_event` 早期统一应用；`set_privacy(True)` 调 `task_board.forget_titles()`，隐私模式下收到的 `items` 也去掉标题。
- 三语台词 `task_board_plan_header` / `task_board_plan_more` / `task_board_subagents`。
- 截图：`python -m shion --snapshot x.png --state desk --chips progress [--lang en|ja] [--chips-side left]`，包含 CLI 会话（2/5，长标题、子代理）、桌面端等待授权（1/3）、乱序完成的 4/4，并把悬停提示画在下方。三语和左侧都看过，截图在 `build/v34-s2/`，不提交。
- 测试：新增 `tests/test_task_progress.py`（27 条）。相关文件（`test_task_progress`、`test_task_board`、`test_task_chips`、`test_task_events`、`test_lines`、`test_controller`、`test_budget_ui`、`test_scheduler_review`）一起跑（`PYTHONUTF8=1`，用主目录 `.venv` 的 Python，日志 `build/v34-s2/related.log`）：`288 passed in 250.68s`。没跑全仓。
- 踩坑：Bash 工具里 heredoc 写含 `\n` 的 Python 补丁会被改坏，补丁脚本改用 Write 写到 scratchpad 再运行。截图 demo 第一次先完成再建后面的任务，按设计变成了新清单（1/1），是 demo 写法问题。
- 未完成人工验收（S4 统一真机验收，见 `docs/v34-plan.md` S4 第 2～5 条）：终端 `claude` 和桌面端 Code 标签各建一次多项清单；子代理 ×1 出现和消失；隐私模式只剩数字；不建清单的对话和 3.3 一样。桌面端 `items` 有一项状态不认识时整张丢掉（S1 记录），留意清单突然不显示。
- 下一步：用户审 S2（2026-11-30 已审过，通过）。

### 2026-11-30 诗音 3.4.0-S1 · hook 与服务端（分支 `feature/v34`，未推送）

- 依据 `docs/v34-plan.md` S1（含 S0 调整），用户审过。
- `tools/hooks_config.py` 的 `EVENTS` 加 TaskCreated / TaskCompleted / SubagentStart / SubagentStop（默认 5 秒、无 statusMessage、无 matcher）。
- `hooks/shion_hook.py`：4 个新事件只观察，发 `task_created` / `task_done` / `subagent_start` / `subagent_stop`，只带会话、`project`、`task_id`、`title`（≤80 字，隐私模式或读档失败不发）、`agent_id`、`agent_type`，永远不输出。PostToolUse 遇到 TaskUpdate、`mcp__ccd_turn__update_plan`、`mcp__ccd_turn__wrap_up` 时把清单变化作为 `task` 附在 `tool_done` 上，原有输出不变；工具名和参数键在 `CLI_TASK_TOOLS` / `CLI_TASK_KEYS` / `DESKTOP_PLAN_TOOLS` / `DESKTOP_PLAN_KEYS` 一张表里，解析失败静默跳过；`task` 超过 3600 字节先截标题再去标题（服务端 `/event` 上限 4096）。
- `shion/server.py`：`clean_title` / `clean_task_id` / `clean_task`，不合法只丢字段。`shion/controller.py`：4 个新事件入口直接返回（只记类型和会话），不算工作、不触发小动作，S2 再接。
- 升级兼容：老安装少新事件会被判 `stale`。启动时检查一次，stale 就弹“重新连接”面板（首次引导没选时让给引导，选“以后再说”本次启动不再提示）；stale 时右键菜单 Claude Code 子菜单多一项一键“重新连接”。都走原来的合并写入和备份。三语台词、三语 README 升级说明、`docs/spec.md` 同步；`bundle_smoke.py` 事件表和 `bundle_check.py` 的“老配置升级”检查已加，本次没打包，没跑。
- 测试：新增 `tests/test_task_events.py`（59 条）、`tests/test_reconnect_ui.py`（18 条）。相关文件（`test_hook`、`test_server`、`test_connection_config`、`test_connection_ui`、`test_install_hooks`、`test_bundle_smoke_env`、`test_lines`、`test_per_session_remote`、`test_session_labels`、`test_interrupt`、`test_hook_latency`、`test_app_server`、`test_controller` 和两个新文件）一起跑（`PYTHONUTF8=1`，日志 `build/v34-s1/related.log`）汇总原文：

  ```
  5 failed, 579 passed in 275.22s (0:04:35)
  ```

  5 条失败（`test_hook::test_launch_sets_source_only_on_child_environment`、`test_connection_ui::test_menu_startup_toggle_repair_and_error`、`test_connection_ui::test_source_startup_command_runs_from_unrelated_workdir`、`test_install_hooks::test_scripts_roundtrip_with_backup`、`test_install_hooks::test_install_creates_missing_file`）都是 worktree 没有 `.venv` 的已知项。临时建 `.venv` junction 只重跑这 5 条：`5 passed in 9.05s`（`build/v34-s1/rerun-with-venv.log`），junction 随后已解除。没跑全仓。
- 踩坑：`find_action` 找不到时抛 AssertionError，不返回 None；`wrap_up` 参数为空也算收尾信号。
- 下一步：S2 任务进度芯片。另记两条给 S2：
  - 终端（CLI）里一项任务完成时，TaskCompleted 和 PostToolUse 的 TaskUpdate(completed) 会各来一次，要按任务 ID 去重。
  - 桌面端清单（`update_plan` 的 `items`）只要有一项状态不认识，hook 和服务端都会把整张 `items` 丢掉；S2 验收时留意有没有清单突然不显示。

### 2026-11-30 诗音 3.4.0-S0 · 任务事件探针（分支 `feature/v34`，未推送）

- 依据 `docs/v34-plan.md` S0（计划本身也随本次提交进仓库）。新增 `tools/probe_task_events.py`，不改产品代码。hook 只登记在被忽略的 `build/probe-task-events/proj/`，无头运行用 `--setting-sources project --strict-mcp-config`，没碰用户级设置和诗音的 hook。
- 结论写在 `docs/experiments/task-events-probe.md`：标题 `task_subject`、ID `task_id`、另有 `task_description`，没有 activeForm；进行中没有专门事件，但 PostToolUse TaskUpdate 有 `statusChange`；ID 会话内递增，跨轮和压缩都延续；无头模式没有 TodoWrite；子代理工具事件带 `agent_id`；压缩会产生没有 Start 的 SubagentStop。
- 和计划不符、要改设计的：S2"全部完成后再来 TaskCreated 视为新清单"（清单不会自己清空）；当前任务可以用 `statusChange` 定。
- 风险（未验证）：桌面端 Code 标签的会话里没有 TaskCreate 工具，可能收不到任务事件。
- 踩坑：字符串形式的 hook 命令在本机由 PowerShell 执行，带引号的路径开头会语法错误，hook 退出码 1、什么都没记；改用 exec 形式（`command` + `args`）。
- 桌面端补测（同日）：桌面端 Code 标签的清单走 App 的 MCP 工具 `mcp__ccd_turn__update_plan`（收尾 `mcp__ccd_turn__wrap_up`），没有 TaskCreated / TaskCompleted；会加载项目 hook，这两个工具会触发 PostToolUse。前两次桌面端试验无效：会话开在 worktree 根目录，没加载探针 hook；第三次把临时项目放到仓库外的独立目录才测到。
- 用户决定：**CLI 的 Task 工具和桌面端 `update_plan` 两边都支持**。`docs/v34-plan.md` 已按事实调整 S1、S2（标"S0 调整"）：现有 PostToolUse 已是 matcher `*`，不加新 matcher，在里面额外解析 TaskUpdate / `update_plan` / `wrap_up`，原有输出不变；清单分 `task` / `plan` 两种来源；孤立的 SubagentStop 忽略。
- 踩坑：桌面端会话的工作目录以 App 记录的为准，在仓库里的子目录做探针容易开错地方；测 hook 用仓库外的独立目录。
- 下一步：用户过目调整后的 S1/S2 设计，同意后进 S1（先在计划模式出方案）。

### 2026-11-30 诗音 3.3.1 · 已发布

- 用户确认后发布。`origin/master` 从 `b447bf6` 快进到 `2f410d1`（7 个提交），附注标签 `v3.3.1` 指向 `2f410d1`。只推了 `master` 和 `v3.3.1`。
- [Shion 3.3.1](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.3.1) 于 2026-11-30T07:48:06Z（UTC）发布，标为 Latest，正文是 `build/release-notes-3.3.1.md`（英中日，含 SHA-256）。
- 附件 `Shion-3.3.1-win64.zip` 为 75,127,955 字节，GitHub 记录的 SHA-256 为 `401b30470c5f368e194fdd3e45128016f209c32993c45bc483ea37a5cb7afbb5`，与本地包一致。
- 发布后核对：远端分支和标签指向与本地一致，仓库 PUBLIC、默认分支 `master`，远端 564 个文件与本地一致，没有 raw、build、dist。
- `docs/v331-plan.md` 仍未跟踪，没有上传。
- 下一步：日常使用中留意 `shion.log` 的 `shion.v3.prewarm` 记录。后续候选：`test_statusline_timeout_ends_the_whole_process_tree` 在 `PYTHONUTF8=1` 下的解码失败；3.3.0 记录的其余候选。

### 2026-11-30 诗音 3.3.1 · 发布前检查通过，等用户确认发布

- 目标 `iLLyaaaaaa/shion`（PUBLIC，默认分支 `master`）；`origin/master` 在 `b447bf6`，本地只超前不落后；远端没有 `v3.3.1`。许可证和可见性不变。
- 推送范围内：Author / Committer 邮箱都是 noreply，提交消息里只有 noreply 地址；没有二进制或大文件，没有已跟踪却被忽略的文件。本机没有 gitleaks，用正则扫了完整补丁，未发现秘密、个人信息或本机用户名 / 机器名；`check_private.py --ref HEAD` 通过。
- 安装包：ZIP 的 SHA-256 与打包记录一致，412 项，其中 410 个程序文件与真机验收那次的哈希清单逐一相同，两份 LICENSE 与仓库一致。打包提交 `4efe678` 之后只改了文档、替换器和它的测试，不进安装包。
- 发布说明草稿 `build/release-notes-3.3.1.md`（英中日，含 SHA-256）。
- 踩坑：Git Bash 的 `grep -ciF` 查本机名字时直接崩溃（Aborted），改用 Python 重查。
- 下一步：用户审阅发布说明并确认后，推送 `master`、打附注标签 `v3.3.1`、推标签、发 Release 并上传 ZIP。

### 2026-11-30 诗音 3.3.1 · 真机验收通过（未推送、未发布）

- 用修复后的 `build/3.3.1/start_replacer.cmd` 完成替换，用户回复“验收通过”（整体确认，未逐条回报）。
- 核对：`status.json` 为 `complete`，安装 410 个文件、旧版 410 个、存档备份 10 个文件；`Shion-dev` 的 exe 版本 3.3.1；没有残留锁文件。旧版和存档备份目录后缀 `before-3.3.1-20261130-153706-298781`。
- 当时的 `shion.log` 里没有 `shion.v3.prewarm` 记录；替换后运行时间还短，后续日常使用中再留意。
- 下一步：发布 3.3.1（推送、打标签、发 Release 需用户确认，先按发布规范做推送前检查）。

### 2026-11-30 诗音 3.3.1 · 修复替换器 cmd 解析错误（真机验收中）

- 首次真机双击失败：cmd 报两处“is not recognized”，随后提示锁文件已存在。用户同意后修复（超出原定“只改版本号”的范围）。
- 原因（临时目录里用无害副本复现，起始代码页 936 / 437 / 65001 都出现）：`.cmd` 含中文时 cmd 读错行位置，半句中文被当成命令，**连 `pause` 确认一起被跳过**，第一次双击直接开始了替换。原测试只检查生成的文字，从没交给 cmd 执行过。
- 修法：`start_replacer.cmd.template` 改为纯 ASCII（去掉 `chcp`）；`make_cmd.py` 拒绝任何非 ASCII 结果；中文提示、回车确认（新参数 `--confirm`，Ctrl+C 或没有输入就取消，不建锁、不查进程）和结果提示都移到 `replace_when_idle.py`。确认后会提示校验复制期间不要关窗口。
- 测试：`tests/test_replacer.py` 46 条通过（新增：拒绝非 ASCII、确认取消 / 通过、三种起始代码页下真的用 cmd 执行渲染结果）。只跑了这个文件。另用空输入实际运行了重新生成的 `start_replacer.cmd`：提示完整、直接取消。替换器不在安装包里，没有重新打包，ZIP 和哈希清单不变。
- 第一次启动停在复制暂存目录阶段（410 个文件复制了 144 个），安装版没被改名或改动；中途停下的原因未确认。已删除遗留的 `replacement.lock` 和半成品 staging 目录（删前确认没有替换器进程、目录里没有 reparse point）；那次的存档备份保留。
- 踩坑：`.cmd` 里不能放中文，`chcp 65001` 也不行；生成的脚本必须真的运行一次再交给用户。
- 下一步：重新双击 `build/3.3.1/start_replacer.cmd` 做真机验收。

### 2026-11-30 诗音 3.3.1 · 本地打包（未推送、未发布，待真机验收）

- 版本号改为 3.3.1（`shion/__init__.py`、两个测试里的版本断言、三份 README 的下载文件名），提交 `4efe678`。没有改其他代码。
- 全量 pytest（`PYTHONUTF8=1`，加 `-X faulthandler`，日志 `build/3.3.1/pytest-full.log`）汇总原文：

  ```
  FAILED tests/test_stamina.py::test_statusline_timeout_ends_the_whole_process_tree
  1 failed, 3257 passed, 12 skipped, 3 warnings in 3833.20s (1:03:53)
  ```

  这次全仓没有出现 access violation。
- 唯一失败项：测试用 `text=True` 读 `tasklist` 输出，中文系统给 GBK，UTF-8 模式下读取线程抛 `UnicodeDecodeError`，`stdout` 变成 None 后 `TypeError`。单独跑：`PYTHONUTF8=1` 失败，不开则通过（`build/3.3.1/stamina-{utf8,default}.log`）。是测试写法问题，本次按要求没改；后续候选：给这个 `subprocess.run` 指定编码或 `errors="replace"`。
- 打包（不带 `PYTHONUTF8`）：142 项自检通过；`dist/Shion` 410 个文件、168,893,062 字节，exe 版本资源 3.3.1；`dist/Shion-3.3.1-win64.zip` 75,127,955 字节 / 412 项，SHA-256 `401b30470c5f368e194fdd3e45128016f209c32993c45bc483ea37a5cb7afbb5`。
- 替换器：`--write-manifest` 记了 410 个文件的哈希，`make_cmd.py` 生成 `build/3.3.1/start_replacer.cmd`。新版替换器还没做过真实替换（只有单元测试），这次真机验收是第一次。
- 下一步：用户按“未完成的人工验收清单”里的 3.3.1 一节验收。通过前不推送、不发布。

### 2026-11-30 诗音 3.3.1-B · 替换器收进仓库并显示占用进程（未发布）

- 依据 `docs/v331-plan.md` 第 B 部分。替换器收进 `tools/replacer/`：`replace_when_idle.py`（以 3.2.0 那份为底参数化：`--version/--source/--target/--evidence`，可选 `--manifest/--data/--wait`，新增 `--write-manifest` 生成源目录哈希清单）、`make_cmd.py`（把模板渲染成 `build/<版本>/start_replacer.cmd`，只替换占位，拒绝 cmd 会解释的字符，统一 CRLF）、`start_replacer.cmd.template`。备份、回滚、哈希校验、锁文件逻辑不变；不强制结束进程，末尾保留 `pause`；仓库里没有个人路径。
- 等待时按类型显示占用进程（本体 / 聊天联动 / Codex 观察端 / hook / 未知），带 PID 或父进程名和处理办法，不打印命令行；进程情况变化时才打印，另外每 30 秒一行进度；存在不到 5 秒的 hook 照样等，但不显示。超时时 `status.json` 的 `stopped` 里带 `processes`。
- **连续 2 次检查（间隔 2 秒）都没有进程才算退出**，替换前的两次检查也一样，避免落在两次 hook 的间隙里、改名时撞上占用。进程和父进程名一次 `Win32_Process` 查询取完；`__main__` 开头对 stdout/stderr 设 `errors="replace"`（`-I` 忽略 PYTHONIOENCODING）。
- 测试：新建 `tests/test_replacer.py`，39 条通过，只跑这个文件。真机只读查询识别出本体 1 个、聊天联动 2 个（由 claude.exe 拉起），每次查询约 1.1 秒。
- 未完成人工验收：发 3.3.1 时用 `make_cmd.py` 生成 cmd，开着 Claude 桌面端双击，应看到"聊天联动"那行提示；从托盘退出 Claude 后替换继续。
- 踩坑：测试用 `importlib` 按路径加载含 dataclass 的脚本时，要先放进 `sys.modules`，否则 dataclass 处理时报 `NoneType` 没有 `__dict__`。cmd 里目录参数要写 `"%~dp0."`，否则结尾反斜杠会转义掉引号；成功/失败分支用 `goto`，不用括号块（路径里的 `)` 会截断）。
- 下一步：打包 3.3.1（A + B），按上面的清单做真机验收。

### 2026-11-30 诗音 3.3.1-A · 预热失败退避重试（未发布）

- 依据 `docs/v331-plan.md` 第 A 部分，只改 `shion/v3_prewarm.py`，新建 `tests/test_v3_prewarm.py`；B（替换器等待提示）未动。
- 预热失败不再永久跳过：按 1 / 4 / 15 / 60 秒退避重试，失败 5 次后放弃。失败记录只存次数、重试时间、是否放弃，不存异常对象（MemoryError 的 traceback 会拖住整帧图像）。
- 捏脸素材、反应脸任务被取消或失败后从 `requested` 移除，可以再请求；取消不算失败。
- 放弃后 `side_ready()` 把该项当作就绪，换边照样进行（主线程现算一次，卡约 45～130ms），不会再卡在当前表情。
- 新增日志 `shion.v3.prewarm`：每项第一次失败 WARNING（带异常栈），之后 DEBUG，放弃时再一条 WARNING；重试成功记 INFO。`Prewarmer.__init__` 写明 `settings` 必须是窗口持有的可变对象（`_evict` 依赖它的 `expression` 实时）。
- 测试：新测试 8 条；相关 5 个文件（`test_v3_prewarm`、`test_v3_prewarm_thread`、`test_v3_side`、`test_v3_display`、`test_v3_gestures`）一起跑 148 过、1 失败，失败项见下；未跑全仓。
- 已知不稳定测试：`test_v3_gestures.py::test_lift_shake_and_landing_never_clip_visible_pixels[320]`，5 个文件一起跑时偶发 1 像素裁切，单独跑通过，与本改动无关。
- 下一步：3.3.1-B（替换器收进仓库并显示谁在占用）。

### 2026-11-29 诗音 3.3.0 · 已发布

- `master` 从 `a7fe9ac` 快进到 `1e5141d`，向 `origin/master` 推送 15 个提交。附注标签 `v3.3.0` 指向 `1e5141d`。只推了 `master` 和 `v3.3.0`。
- [Shion 3.3.0](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.3.0) 于 2026-11-29T13:48:07Z（UTC）发布，标为 Latest，正文用审核通过的英中日说明 `build/release-notes-3.3.0.md`，末尾附 SHA-256。
- 附件 `Shion-3.3.0-win64.zip` 为 75,125,019 字节，GitHub 记录的 SHA-256 为 `9b73c343451cca284485df9f6f3ab3e5b1a2267ad5e1cee4fcbf75723eb3fafc`，与本地包一致。
- 推送前检查：邮箱均为 noreply（含标签作者），没有秘密、个人信息、二进制素材、大文件或已跟踪却被忽略的文件；本机没有 gitleaks，用正则代替。推送后核对：远端分支和标签指向与本地一致，仓库 PUBLIC、默认分支 `master`，远端 559 个文件与本地一致，没有 raw、build、dist。
- 踩坑：扫秘密时 `grep -n` 加的行号让 `^\+` 匹配不到新增行，第一次扫描实际什么都没查，改正后重扫。
- 下一步：移除本 worktree（先扫描并解除 reparse point）；3.3.1 修第 2 条（预热失败退避重试）。

### 2026-11-28 诗音 3.3.0 · 发布前修复与重新打包（版本号不变，真机验收通过）

- 起因：阶段 3 推送前检查通过，`reviewer` 审查找到问题，用户决定先修再发。修复提交 `1a91055`，未推送。
- 换边：缓存着的另一侧没备过当前表情时补请求帧和捏脸素材（原来会一直换不过去）；眨眼途中表情没备好则备好后重新眨；注册时给全部工作表情预热捏脸素材。
- 眨眼遮罩：改为所有眨眼档变化区域的并集加 2 像素边，另补被并集漏掉的原画上眼线残留（只认离最大睫毛块 9 像素内的深色像素，避开刘海）。扫过区域内漏画眼线 0（3.2.0 为 1360～5820），眼区外非睫毛像素不再被重建脸板覆盖。眼睛附近仍有少量原画深色像素是头发和轮廓。对比图在 `build/v330-blink-compare/`。
- 遮罩耗时（只测耗时）：单个表情最慢约 200 ms（改前 104～125 ms）；单侧合计约 1.34～1.40 秒（改前 0.33～0.40 秒）。启动同步预热在并集版上量到 8.7 秒（改前约 8.1 秒），冷换边 1.3 秒，热换边 0.06～0.10 秒（改前超过 30 秒换不过去）；补残留之后这两项没有重测。内存和帧率没测。
- Esc 中断的工具不庆祝（hook 发 `interrupted`）；新的 `prompt` 清掉该会话之前的残留工具，会话保留（查过日志：排队消息会在一轮中间触发 `UserPromptSubmit`，所以不能直接 Stop）；`AskUserQuestion` 等回答不算思考（hook 发 `waits_user`）。`ExitPlanMode` 已走 `plan_ready` → Stop，没有另做。
- 升级：同一安装路径下连接配置与 3.2.0 逐项相同，不用重新连接；新版 hook 打在 exe 里，旧服务端会忽略新字段。
- 测试：全仓连续两次均 3199 通过、18 跳过、6 失败（都是 worktree 没有 `.venv` 的已知项），日志 `build/release-330-pytest-clean-{1,2}.log`。
- **踩坑：全仓中途崩溃，原因未确认。** 修复后前两次全仓都在约 38% 处 access violation（`tests/test_motion_update.py` 处理 Qt 事件时，`v3-prewarm` 线程在 `load_arrays`）。改前版没崩过，但只试了 2 次。发现测试漏关窗口、后台积压约 870 个任务（改前改后都有）；`tests/conftest.py` 加了逐测试清理（停预热线程、销毁本测试新建的窗口）后两次全仓没再崩。离屏压力复现（真实后台线程，反复换边、改尺寸、切状态）改前版和修复版各 15 分钟都没崩，同时复现了改前版的换边卡死（7 次队列已空仍换不过去，修复版 0 次）。以上都不能证明正式程序不会崩，也不能排除与本次改动有关。
- 打包：142 项自检通过，ZIP 75,125,019 字节 / 412 项，SHA-256 `9b73c343451cca284485df9f6f3ab3e5b1a2267ad5e1cee4fcbf75723eb3fafc`；89 个模块、192 个数据文件、两个 LICENSE 与 `1a91055` 一致。旧 ZIP（`fb9ed43e…`）作废。发布说明草稿 `build/release-notes-3.3.0.md` 已换新 SHA-256。
- 新替换器 `build/v330-fix-release-20261128/start_replacer.cmd`：临时目录里验证了成功替换（410 个文件）和注入失败后回滚；已替换到真实安装目录：2026-11-29 替换器记录为“修复版 3.3.0 已经装好”。
- 后续候选（本次不做）：首次审查第 3、8、9（代码侧）、10 条；过长、不进诗音面板的授权请求仍会计时；`AskUserQuestion` 以 `tool_error` 结束时照 3.2.0 晕头；遮罩首次构建可能让主线程短暂等锁；全仓崩溃的根因；暂停时间仍计入工具和工作时长（已写进已知限制）。
- 第二次审查（2026-11-29，只审 `89160d7..1a91055`，逐条核实过）的后续候选：
  - 第 3 条，遮罩构建持锁：每个表情第一次建眨眼遮罩（19 次 `_blink_plate` 加 scipy 形态学），整段持 `_compose_image` 的 RLock，实测 0.12～0.21 秒，只发生一次。后台正建遮罩时，主线程碰上没缓存的帧最多等这么久。和上面"遮罩首次构建可能让主线程短暂等锁"是同一件事。
  - 第 4 条，`prompt` 清掉仍在运行的工具：工具运行中收到排队消息时，`drop_session_tools` 会把它删掉，约 3 秒后专注提前退出；这个工具迟到的 PostToolUse 会被静默忽略（不会误庆祝，但会少一次本该有的庆祝）。没确认 CC 会不会在工具运行中触发 `UserPromptSubmit`，要看真实 hook 日志。
  - 第 6 条，`_work_asking` 没有超时：只有 AskUserQuestion 的结束事件丢了、Claude 又接着调别的工具时，这个会话这一轮剩下的时间会被当成"在等用户"，不进专注；Stop 到了就恢复。不要用"同会话有新的 PreToolUse 就清掉"来修，并行工具和子代理会误清。
  - 第 2 条，预热失败一次就不重试，换边卡在当前表情（确认）：**3.3.1 修**（用户 2026-11-29 决定）。方向：失败后退避重试并记日志，同时覆盖捏脸任务卡在 `requested` 的情况（被取消或没做完时键还留着，不会再提交）。正常运行中只有内存不足会触发，其余失败都要代码出错；现有素材实测左右两侧、两种缩放、全部 18 个表情的预热都通过。另记：`Prewarmer.settings` 只在创建时设置、之后不更新，所以 `_evict` 注释说的“先不动当前表情”实际保护的是创建时的表情，和注释不一致。
- **真机验收通过**（2026-11-29 用户回复“验收通过”，在修复版上）：
  - [x] 工作中把诗音移到屏幕左右两半：能换边，朝向和思考气泡正确
  - [x] 小动作开关开和关两种状态下，左右两侧眨眼正常；捏脸正常
  - [x] 让 CC 跑一个长命令，按 Esc 中断：不庆祝
  - [x] 让 CC 向你提问，等 20 秒以上再回答：没有思考点
  - [x] 打断后发新消息：不残留专注或思考点
- 下一步：用户验收通过并说“推”之后做发布（推送前检查对新提交重跑 → 快进 master → `v3.3.0` → 推送 → Release → 核验）。

### 2026-11-27 工作小动作 3.3.0 · 阶段 2 开关、文档、打包

- 设置菜单加“工作时的小动作”（英 Small motions while working，日 作業中の小さな動き），在“显示任务标签”下面，默认勾选。三语截图经用户确认。
- spec 新增“工作小动作（v3.3.0）”一节；三语 README 各加一句功能说明，下载名改 3.3.0；版本号 3.3.0。动作参数没有改。
- `tools/bundle_smoke.py`：原来要求包里没有 `v3/parts`，改为 parts 里只能有三张 `mouth_*.png`；加了打包版 exe 的 6 张 `--work-motion` 截图。
- 测试：全仓 10 失败、3170 通过、18 跳过（约 44 分钟）。4 个是旧断言（版本资源写死次版本号 2；3 个 a55825f 菜单基线没排除新菜单项），改后所在两个文件 33 项通过，之后没有重跑全仓；另 6 个是 worktree 没有 `.venv`（连接界面 2、hook 启动 1、安装 hook 2、状态栏安装 1）。
- 打包：142 项自检通过，410 个文件 / 168.89 MB；`dist/Shion-3.3.0-win64.zip` 75,123,710 字节，SHA-256 `fb9ed43e46afd91d93d028b61911e8a273a1f0dee46e18be6e86780c6a3e607e`。ZIP 内确认有三张嘴部图。打包版 6 张小动作截图看过。
- **内存和帧率对比没做**：开跑后用户叫停（“性能测试没必要每次都测”），没有可用数据。中途结束的打包版两轮日志没有错误，走的是正常退出路径。以后性能实测先问用户。
- 替换器在 `build/v330-release-20261127/start_replacer.cmd`（结尾 `pause`，用主目录 `.venv` 的 Python）。临时目录验证了成功替换（旧包和存档备份、逐文件核对）和注入失败后的回滚。没有对真实安装目录执行。**移除本 worktree 前要先完成替换**：替换器从本 worktree 的 `dist/Shion` 取文件。
- 踩坑：Bash 里残留一个没有输入源的 `cat > 文件`，整条命令挂住，后面的修改全没执行。
- **用户真机验收通过**（2026-11-28 回复“验收通过”）。替换记录为 complete：新安装 410 个文件，旧包备份 `D:\desktop\tools\Shion-dev-before-3.3.0-20261127-141553-947830`，存档备份在 `%APPDATA%` 下同一时间戳目录。
- 下一步：阶段 3（推送前审查 → 用户说“推” → 合并 master、打 `v3.3.0`、推送、建 Release，三语说明先给用户审；调 `reviewer` 子代理；合并后移除本 worktree，先扫 reparse point）。目前未推送。

### 2026-11-27 工作小动作 3.3.0 · 阶段 1 运行接入

- 小动作已接进真窗口，只由 Claude Code 事件驱动（Codex 走观察文件、Claude 聊天走 `chat_event`，都到不了调度器）。存档加 `work_motion`（默认开），本阶段没有设置界面。调度参数没有改。
- `face_alias` 挪到 `shion/work_faces.py`，预览工具改引用；`focus` / `thinking` / `failure` 三段 GIF（seed 42）改前改后 sha256 相同。
- 调度器只加接口：`event()` 返回开始的短动作名、`sessions` / `active`、`set_waiting()`（授权挂起时该会话的工具不算在跑，结束时重新计时）、`drop_latest()`。查官方 hooks 文档：否决授权只发过 PreToolUse，**不发** PostToolUse / PostToolUseFailure，所以在诗音面板否决时主动删掉那个工具。
- 失败反应：调度器开始 `failure` / `repeat_failure` 时不进 dizzy（`repeat_failure` 不说台词）；安静档、互动中、开关关闭时照 3.2.0。
- 周期点头只在有 CC 会话工作时关闭；只有 Codex 在工作时照旧点头。
- 思考气泡是独立点穿小窗 `shion/work_overlay.py`，跟鼓脸颊那侧镜像（用户选定）。
- 状态机里已经不算工作的会话（超时、中断、临时关闭联动），controller 每次 sync 让调度器也 Stop。
- 预热：专注脸备齐眨眼各档，其余 6 个别名备睁眼和最闭档（全备会超过头部帧缓存上限 64）。
- 截图：`python -m shion --snapshot x.png --work-motion focus|thinking|success|failure|tilt --side left|right`。左右两侧看过。没开小动作的 working / 捏脸 / 摸头截图与改前逐字节相同；敲头截图因星星特效随机，改前自己两次也不同。
- 踩坑：① 派生表情没有自己的捏脸素材，第一次渲染 `KeyError`，现在共用原表情的素材。② 打包清单原来不带 `parts/`，已加三张嘴部图 `mouth_pout/smile/wavy.png`（打包版必需），相关两个测试按此更新。
- 测试：全仓 8 失败、3171 通过、18 跳过（约 49 分钟）。其中 2 个是旧约定（反应脸预热清单、打包清单不含 parts），改测试后所在两个文件 41 项通过；另 6 个在改前代码上同样失败（worktree 没有 `.venv`），修改后没有再跑一次全仓。
- 已知局限：诗音授权面板超时撤回后，用户又在 CC 授权框里否决，诗音收不到事件，那个工具会挂到这一轮 Stop，期间可能出思考点。
- **真机验收**（已随阶段 2 通过）：让 CC 连续跑工具，看低头、思考、成功、失败、歪头；拖动 / 捏脸时小动作立即停；换到屏幕左半边时气泡在左侧；在诗音上同意 / 否决后不会冒出多余的思考点。
- 下一步：阶段 2（设置开关、三语文案与截图、spec / README、版本 3.3.0、打包、内存和帧率实测）。派生表情会多占一些捏脸缓存，内存对比放在阶段 2。

### 2026-11-26 诗音工作状态小动作 · 第 7 轮只保留哈欠

- 从 `58f66fd` 延续离屏原型。疲劳动作只保留哈欠，连续工作 30 分钟触发首个哈欠，之后每 4～6 分钟一次。哈欠的表情、姿势和时序沿用现有设置。
- 哈欠之间的犯困表现暂不做，现有眼部素材演不出困意，需要专门的犯困眼素材。
- 移除原型的慢眨眼调度、参数、渲染互斥和专项测试。核对半睁眼在调度与预览中已无引用，普通眨眼恢复原有逻辑。
- `build/work-motion/` 重出 `tired.gif` 和 `session.mp4`。疲劳短片保留完整哈欠和回到工作姿态的过程，会话仍为 60 秒。 抽帧核对了 4.90 秒短片中的哈欠，以及会话约 40 秒处的普通眨眼。58 项相关测试通过。

### 2026-11-25 诗音工作状态小动作 · 第 6 轮犯困慢眨眼

- 从 `cf8b290` 延续离屏原型。两个哈欠之间仍按间隔的 40%～45% 安排一次疲劳动作，改为犯困慢眨眼。用现有眼部闭合曲线，闭合 0.4 秒、保持 0.6 秒、睁开 0.5 秒。闭合时整头额外下沉 6 原图像素，睁眼开始后 0.3 秒回到当前姿势；专注时即从 17 像素回到 11 像素。
- 慢眨眼期间到结束后 1 秒，暂停普通眨眼。暂停期间开始的普通眨眼不会跨过恢复边界补播。离屏预览还提前拦截与起点相邻的一次普通眨眼，解决疲劳短片看起来连续眨两次的问题。删除了小动作调度和预览里的半睁眼，现有哈欠继续使用原来的姿势、表情和时序。
- `build/work-motion/` 重出 `tired.gif` 和 `session.mp4`。核验慢眨眼时间轴、头部复位、普通眨眼互斥和手势中断后的恢复。 62 项相关测试通过。

### 2026-11-25 诗音工作状态小动作 · 第 5 轮

- 从 `30aa9e0` 延续离屏原型。专注角度为 0°，整头下沉 11 原图像素，眼部额外下移 2 像素。通过原有整头渲染路径完成 0.4 秒下沉和 0.5 秒回升。歪头仍为 4～6°，0.4 秒缓入、0.6 秒停留、0.6 秒回正，回正阶段保留眨眼。
- 火花在卡片尺寸下难以辨认，暂不做；打字感等以后有分层手臂再补。
- `build/work-motion/` 重出 `focus.gif`、`screen-left/focus.gif`、`tilt.gif` 和 `session.mp4`。 两份专注预览均为 10.50 秒，歪头为 4.83 秒，会话视频为 60 秒、480 × 360、30 fps。抽帧核对专注下沉与回正、两侧歪头及眨眼。58 项相关测试通过。

### 2026-11-25 诗音工作状态小动作 · 第 4 轮整头联动

- 从 `5fc4b5d` 延续原型。专注、歪头和回正眨眼统一走敲头使用的 V3 整头网格路径。先合成皮肤、脸板、五官、腮红、脸颊网格、头发和饰物，再按同一 neck 枢轴转动和平移。专注眼部额外下移 2 原图像素。派生表情只在部件有变化的位置修改原画脸板。
- 定位到普通脸板眨眼遮罩外扩 8 像素时，会用重建脸板覆盖眼区之外的原画像素。固定开合度和姿势复核了左右脸，收窄到 2 像素抗锯齿边界。使用原有运行时窗口模拟摸头，在约 2.50° 歪头、已缓存闭眼补丁的条件下取到开合度 0.15。固定姿势对照检查未发现眼区下方或脸轮廓随眨眼跳位，普通眨眼和离屏原型共用这次脸板修复。
- 火花改为橙黄色（`#F1AA4D` / `#FFD47C` / `#E98A3E`），保留深色描边。两个锚点位于电脑上沿外侧留白，按 `arms_hold` 原点定位，换边时交换锚点及方向。火花绘制在人物背后，电脑、手和蝴蝶结可自然遮挡，尺寸、寿命与节奏沿用第 3 轮。
- `build/work-motion/` 重出 `focus.gif`、`screen-left/focus.gif`、`tilt.gif` 和 `session.mp4`。成片验收图包括 `focus-head-overlay.png`（0.00 和 1.50 秒等权叠加）、`tilt-blink-3x.png`（2.200～2.467 秒连续九帧）和 `focus-sparks-3x.png`（两侧各追踪同一颗火花的三个时刻）。
- 192 项相关回归与 2 项窗口摸头专项通过。最终专项 35 项通过，含脸部各层坐标、两侧脸板眼区、眨眼与摸头反应脸的几何固定测试。

### 2026-11-25 诗音工作状态小动作 · 第 3 轮幅度验收

- 基于 `af11fac` 调整离屏专注和键盘火花。专注绕 neck 向电脑倾斜 5.5°、下移 11 原图像素，眼部仍下移 2 像素。入场、保持、回正时序沿用第 2 轮。
- 键盘火花每阵 3～5 颗，填色边长 10～16 原图像素，向上和向外的合计位移 25～40 原图像素，寿命 0.45 秒。填色加深，外沿加 1 成片像素的深色描边。发射间隔、两侧手指锚点和停发条件沿用第 2 轮。
- 产物在独立 worktree 的 `build/work-motion/`。重出 `focus.gif`、`screen-left/focus.gif` 和 `session.mp4`（60 秒，480 × 360，30 fps）。用 `tools/work_motion_preview.py session-mp4 --seed 42` 可单独生成会话视频，保留上一轮的会话 GIF。
- 原尺寸抽帧确认两侧的低头和火花能辨认。`focus-sparks-3x.png` 取最终 GIF 在 2.40、2.53 和 2.73 秒的手部帧，3 倍放大并用角标跟踪同一颗火花。`focus-head-compare.png` 对比 0.00 和 0.60 秒的头部。专项和相关回归合计 55 项通过。

| 本轮参数 | 值 |
| --- | --- |
| 专注 | `FOCUS_ANGLE` 5.5°，`FOCUS_DROP` 11，`FOCUS_EYE_DROP` 2 |
| 键盘火花 | `SPARK_COUNT` 3～5，`SPARK_SIZE` 10～16，`SPARK_TRAVEL` 25～40，`SPARK_DIRECTION` 向外水平线上方 27～63°，`SPARK_LIFETIME` 0.45 秒 |
| 填色与描边 | `SPARK_COLORS` #A79588 / #E6CEA6 / #DF8847，`SPARK_OUTLINE` #5B4037，`SPARK_OUTLINE_PX` 1 成片像素 |

### 2026-11-25 诗音工作状态小动作 · 第 2 轮 GIF 原型

- 在 `feature/work-motion` 的 `f5d9731` 上迭代离屏原型。`shion/work_motion.py` 仍只接收模拟时钟、Claude Code hook 元数据、活跃度和互动开关。工具按会话和调用 ID 配对，缺 ID 的调用按会话内串行处理。Stop 后 5 分钟内接续保留累计工作时长，停工期间暂停计时。
- 打字轻颠改为专注时低头，余韵结束后回正，发丝和呆毛只在过渡中摆动。两侧脸颊分别试了眼部件下移 2 和 3 原图像素，保留 2 像素，抽帧检查眼白、轮廓与刘海贴合。预览沿用静态 working 姿势，成功反应保留点头。手臂微动需要单独的手臂部件。
- 键盘粒子发射点按 `arms_hold` 上的两处手指位置定位。换边后交换发射点并反向外飘。工具都结束时，只允许已经开始的一阵继续发射。安静档只显示专注姿态和呼吸。成功、失败和哈欠时清掉可见粒子并暂停发射，动作结束后按当时的工具状态继续。
- 思考用 pout 嘴和逐个出现的点。冷却内再次失败只覆盖 wavy 嘴，持续 1.5 秒。哈欠和半睁眼沿用现有资产。互动立即结束短动作和专注叠加，松开后按当时的工具状态恢复持续动作。
- 产物在独立 worktree 的 `build/work-motion/`，480 × 360，30 fps 取帧。两侧打字预览改名为 `focus.gif` 和 `screen-left/focus.gif`。6 秒工具链之后保留 3 秒余韵、0.5 秒回正和 1 秒静止。重出了 `thinking.gif`、`failure.gif`、`success.gif` 和 `session.gif`，沿用第 1 轮的 `tilt.gif` 和 `tired.gif`。
- 60 秒会话预热了前 29:38 的工作时长，演示用 40 秒的哈欠间隔。字幕位于人物下方。会话 GIF 每帧单独计算 256 色调色板并关闭抖色，超过 5 MB 时，用本机 FFmpeg 从渲染的 RGB 帧另出 `session.mp4`。 本次 GIF 54.74 MB，1,800 帧都有独立调色板，MP4 1.84 MB，两份均为 60 秒。脚本可加片段名（左半屏用 `focus-left`）和 `--seed`，默认种子为 42。产物由 Git 忽略。
- 假时钟和固定种子的调度专项 24 项，与 V3 状态姿态和 README 媒体测试合跑共 54 项通过。另用 50 个种子核对了模拟会话的动作覆盖。
- 验收看低头与回正、键盘粒子的分阵节奏和换边、再次失败的波浪嘴、思考气泡，以及 60 秒会话的轮廓与字幕。运行逻辑接入留到后续。

所有动作参数都在 `shion/work_motion.py` 顶部。时间为秒，位移为原图像素，角度为度。

| 动作 | 参数 |
| --- | --- |
| A 专注 | `FOCUS_GRACE` 3，`FOCUS_ENTER` 0.4，`FOCUS_EXIT` 0.5，`FOCUS_ANGLE` 2.5，`FOCUS_DROP` 3.5，`FOCUS_EYE_DROP` 2，`FOCUS_HAIR` 1.1，`FOCUS_AHOGE` 3 |
| A 键盘粒子 | `SPARK_COUNT` 3～6，`SPARK_STEP` 0.08～0.25，`SPARK_GAP` 0.5～1.5，`SPARK_SIZE` 2～4，`SPARK_RISE` 6～12，`SPARK_OUT` 6～12，`SPARK_LIFETIME` 0.3，`SPARK_COLORS` #E3DCD5 / #FFFDF5 / #F6A65E，`SPARK_GLOW` 0.33，`SPARK_GLOW_RADIUS` 3，`SPARK_HAND_OFFSETS` (181, 162) / (402, 202)，相对抱电脑裁片的 rig 原点 |
| B 歪头 | `TILT_WAIT` 3～6，`TILT_ANGLE` 4～6，`TILT_IN` 0.4，`TILT_HOLD` 1.2，`TILT_OUT` 0.6，`TILT_BLINK_AT` 0.29，`TILT_BLINK_LENGTH` 0.18，`BLINK_CLOSED` 0.06 |
| C 思考 | `THINK_AFTER` 20，`THINK_DOT_STEP` 0.4，`THINK_DOT_COUNT` 3 |
| D 成功 | `SUCCESS_LONG` 5，`SUCCESS_CHANCE` 0.25，`SUCCESS_COOLDOWN` 30，`SUCCESS_LENGTH` 0.6，`SUCCESS_NOD` 8，`SUCCESS_AHOGE` 4，`SUCCESS_AHOGE_CYCLES` 2 |
| E 失败 | `FAILURE_COOLDOWN` 60，`FAILURE_IN` 0.15，`FAILURE_HOLD` 0.8，`FAILURE_OUT` 0.35，`FAILURE_ANGLE` −3，`FAILURE_LIFT` −4，`REPEAT_FAILURE_LENGTH` 1.5 |
| F 疲劳 | `YAWN_AFTER` 1800，`STOP_GRACE` 300，`YAWN_GAP` 240～360，`YAWN_RISE` 0.7，`YAWN_HOLD` 1.0，`YAWN_FALL` 0.8，`YAWN_LIFT` −8，`YAWN_STRETCH` 0.015，`HALF_EYE_FRACTION` 0.40～0.45，`HALF_EYE_LENGTH` 2 |
| 短动作 | `SHORT_GAP` 8～15，失败可立即覆盖当前短动作 |

### 2026-11-24 诗音 3.2.0 · 已发布

- `master` 快进到 `a0c2377`，向 `origin/master` 推送 22 个提交。附注标签 `v3.2.0` 指向 `a0c2377`，`v3.1.0` 指向 `03a92aa`，3.1.0 内容并入 3.2.0。已核对 GitHub 上的分支和标签指向，发布提交的 552 个文件与本地 Git 清单逐项一致。
- [Shion 3.2.0](https://github.com/iLLyaaaaaa/shion/releases/tag/v3.2.0) 于北京时间 19:21:46 发布，标为 Latest。正文使用审核通过的英中日说明，末尾附 SHA-256。`v3.1.0` 仅保留标签。
- GitHub 附件 `Shion-3.2.0-win64.zip` 为 75,099,049 字节。GitHub 记录的 SHA-256 为 `084297a704a6a47aa69eee7d23068d53c187e2097bb992cbfff605377997f9d6`，与本地包一致。

### 2026-11-24 诗音 3.2.0 · 合并与本地打包

- `71d81ef` 保留了「计划待确认已搁置」记录。`38b851c` 把 `fix/codex-chip-states` 非快进合并到 `feature/quota-budget`。进度冲突保留两边内容并按日期排列。确认无 reparse point 后移除 `shion-codex-chips` worktree。
- 应用版本、三语 README 下载名、规格及发布测试更新至 3.2.0。EXE 字符串和四段数值版本由构建脚本生成。当前文件的版本已核对，历史记录保留原版本号。
- 全仓收集 3131 项，分两段完成，合计 3117 通过、14 跳过。第一段中止前的两项失败是菜单和 EXE 数值版本断言未更新，修正后与剩余用例一并通过。日志在 `build/v320-release-20261124/pytest-full.log` 和 `pytest-resumed.log`。
- `tools/bundle_smoke.py` 129 项通过。核对 PE 文件和产品版本均为 3.2.0，隔离原生窗口托盘可见，正常退出码为 0。首次烟测的临时路径位于源码下，触发了路径隔离检查，换用系统临时目录后通过。报告在 `build/v320-release-20261124/bundle-smoke/report.json`。
- 目录包在 `dist/Shion/`，共 407 个文件。ZIP 在 `dist/Shion-3.2.0-win64.zip`，75,099,049 字节，含运行目录和两份许可，包内文件逐一验证。SHA-256 为 `084297a704a6a47aa69eee7d23068d53c187e2097bb992cbfff605377997f9d6`。
- 替换器在 `build/v320-release-20261124/start_replacer.cmd`，先提示退出诗音，末尾执行 `pause`。隔离测试验证了存档和旧包备份、替换后文件校验，以及验证失败时的回滚。
- 诗音及客户端辅助进程正常退出后，已原地替换 `D:\desktop\tools\Shion-dev`。安装目录的 407 个文件与构建清单逐项哈希一致，EXE 文件和产品版本均为 3.2.0。旧包备份在 `D:\desktop\tools\Shion-dev-before-3.2.0-20261124-143908-704660`，存档备份在 `%APPDATA%\Shion-appdata-before-3.2.0-20261124-143908-704660`，共 10 个文件。替换状态记录在 `build/v320-release-20261124/status.json`。

### 2026-11-24 Codex 任务标签 · 按顺序配对授权

- 第 0 步按本机 `codex --version` 报告的 `0.171.0-alpha.13` 核对了对应发布源码 `581161ab`。同一次调用由工具注册表先等待 `PreToolUse`，再进入工具处理与授权路径触发 `PermissionRequest`。未发现同一调用反向触发的路径。 [工具注册表](https://github.com/openai/codex/blob/581161ab41e643d942e1e1b5f561034060bf18e3/codex-rs/core/src/tools/registry.rs#L896-L1017) · [授权入口](https://github.com/openai/codex/blob/581161ab41e643d942e1e1b5f561034060bf18e3/codex-rs/core/src/tools/approvals.rs#L595-L625)
- 并行工具使用共享锁，别的调用可以在这两个 hook 之间发出 `PreToolUse`。拒绝会使执行审批返回错误，`PostToolUse` 只在工具成功且有后置载荷时触发。这个版本的 hook 事件定义没有 `PostToolUseFailure`。 [并行派发](https://github.com/openai/codex/blob/581161ab41e643d942e1e1b5f561034060bf18e3/codex-rs/core/src/tools/parallel.rs#L330-L381) · [后置 hook](https://github.com/openai/codex/blob/581161ab41e643d942e1e1b5f561034060bf18e3/codex-rs/core/src/tools/registry.rs#L1013-L1045) · [事件定义](https://github.com/openai/codex/blob/581161ab41e643d942e1e1b5f561034060bf18e3/codex-rs/hooks/src/schema.rs#L103-L127)

- 在 `fix/codex-chip-states` 的 `8a037c5` 上实现规则一。只有一项在跑且没有未配对请求时，`TaskLedger` 用该工具 ID 登记、去重并向 Scheduler 返回配对结果。对应工具有结果即清除等待，并行有歧义或拒绝后无结果时由轮次结束或中断兜底。Codex hook 投影继续只传生命周期元数据，诗音只观察授权。
- 同轮已收到工具结果且无新工具在跑时，忽略可能迟到的无 ID 请求。接收时间早于新工具开始的乱序请求也会被忽略。如果旧请求直到新工具开跑后才进入观察通道，且元数据与新请求完全相同，两者无法区分。
- 相关测试共 168 项通过，覆盖标签、调度、观察接入、租约和配置。真实桌面端留待日常使用中验证，审阅后再决定合并。

### 2026-11-24 Codex 任务标签 · 授权等待配对

- 在 `fix/codex-chip-states` 上从 `03a92aa` 修复授权等待。按同会话、同轮次和 `tool_use_id` 配对后置工具事件，逐个清除待确认请求。缺 ID 的请求保留到轮次结束或中断。独立请求记录继续使用原有解决事件，诗音只做观察。
- 相关测试 189 项通过，覆盖自动与手动批准、拒绝、并行工具和缺 ID。当前 Codex `PermissionRequest` 公开输入和诗音安装的投影都没有 `tool_use_id`，这类真机请求无法配对。真实桌面端行为留待日常使用中验证。
- 计划待确认已搁置。当前 Codex CLI 对应源码从审批策略生成 `permission_mode`，`Stop` hook 未提供可区分计划待确认和普通轮次结束的字段。暂不跑探针，等 Codex hook 提供可靠字段后再评估。

### 2026-11-24 诗音 3.2.0 · 额度预算阶段 4「每日总计 + 文档」

- 每日总计复用周报的本地当天 token 数据。CC 工作期间按 60 秒间隔主动刷新，Stop 后立即请求刷新。检查点只读已发布的扫描结果。首次扫描未返回、扫描失败或结果跨日时，用量视为未知。每日判断日志只写用量、上限、扫描距今时间和结果。
- 每日总计优先于会话预算。因每日总计暂停的会话共用一个面板，可一起继续或结束。面板重选的上限只在当天有效，超时结束整个每日暂停组。托盘悬停显示用量和上限，80% 提醒按本地日期和上限去重。
- 规格及中英日 README 已补充预算和托盘章节。三语发布说明草稿在 `build/release-notes-3.2.0.md`。三语合成截图在 `build/quota-budget-stage4/screenshots/`，托盘提示是 Qt 文案预览。
- 相关回归 580 项通过、4 项跳过。最后补跑每日总计和后台扫描 18 项通过，历史菜单快照 3 项通过。
- 用户已确认截图。托盘首行显示本地化名字，未知用量显示统计中，确认零用量后显示 0。每日暂停面板在标题下显示会话数，更新计数时保留原有按钮。补跑每日预算、预算界面、暂停面板和语言测试，103 项通过、1 项跳过。
- 复跑遥控时修复了 Windows 同一计时刻度内结束上一轮后误停新检查点的问题。按会话结束代数区分先后，回归覆盖同一刻度中旧检查点结束、新检查点按当前预算等待。
- 阶段 3 和阶段 4 等待合并真机验收。等 `fix/codex-chip-states` 完成后再一起合并、改到 3.2.0、跑全仓测试和打包。

### 2026-11-24 诗音 3.2.0 · 额度预算阶段 3「界面」

- 阶段 2 真机验收通过。默认预算 30 万，累计 31.3 万时在检查点暂停，选「不限」后完成。每次计量 10～20 毫秒。
- 按确认的方案 A 在 CC 标签第二行显示用量。工作中的 CC 标签也支持右键选预算。新会话默认预算在「设置」里修改。每个会话的每个预算值只播报一次 80% 提醒，去重记录跟随会话预算保存。
- 任务悬停最多显示 200 字的提示词开头，另列当前操作和 token 用量。隐私模式保留数字并使用会话编号。三语预算面板和托盘菜单已接通。无托盘环境直接跳过创建。
- 合成数据的三语 Qt 截图及阶段 3 真机验收步骤在 `build/quota-budget-stage3/`。真实 CC 下的提醒、暂停、切换预算，以及系统托盘的点击和多屏定位等待真机验收。每日总计留到阶段 4。

### 2026-11-23 诗音 3.2.0 · 额度预算阶段 2「暂停」

- 阶段 1 的真实会话计量和独立探针一致，均为 394860 token。阶段 2 在 `feature/quota-budget` 实现会话预算。首次取得计量结果时复制当时的默认值，预算和最近活动写入存档，闲置满 7 天回收。累积用量由 transcript 恢复。
- 启用「统计用量」时，检查点按已读用量触发预算暂停。预算与手动暂停可同时存在。重选档位、自定义或不限只解除预算暂停。「结束这一轮」和预算超时均结束该会话的当前轮次。
- 用户已确认三语面板预览。相关 pytest 419 通过、4 跳过。冻结版验证了三语面板、30 万 token 到线、预算落盘和超时。`bundle_smoke` 127 项通过，保留原生窗口启动、内存采样和正常退出检查。
- 截图、测试 ZIP、替换器和真机步骤在 `build/quota-budget-stage2/`。替换器在临时目录验证了替换和备份，待用户真机验收。下一阶段是任务标签预算显示、右键菜单、设置和 80% 提醒。每日总计留到阶段 4。

### 2026-11-23 诗音 3.2.0 · 额度预算阶段 1「计量」

- `feature/quota-budget` 从 `feature/model-breakdown` 的 `6244adc` 开出。周报和预算共用 transcript 元数据解析、五项 token 和去重规则。预算按会话增量累计主记录与子代理，观察时回收闲置超过 24 小时的会话。
- 两个 CC 检查点随首次请求传入 transcript 路径。服务端校验 Windows 路径边界和链接，读取预算为 50 毫秒，按现有「统计用量」开关写 INFO。日志只含会话前八位、计数和耗时，现有暂停与中断照常。
- 周报、预算、hook 和服务端相关测试 489 项通过、4 项跳过。默认和 Haiku 两次真实 CC 请求均在工具调用前返回 API 403。源码版与两个 hook 的隔离记录验证通过，均写入累计 1275 token 的日志。源码版已正常退出。
- 下一步补验真实 CC 的计量日志，与周报核对用量，再进入阶段 2。全仓测试留到合并前。

### 2026-11-23 周报模型用量与 Fable 5.2 计价

- `feature/model-breakdown` 从 `master` 的 `03a92aa` 开出。价格表按 2026-11-23 官方费率加入 Fable 5.2 和 Mythos 5.2。测试确认新增前缀会触发一次全量重扫，下一次恢复增量扫描。
- 周报按模型汇总 token 和 API 估价。三语卡片显示用量前三的模型及占比，余项和未知模型合入“其他”，排除 `<synthetic>`。无额度时收起额度行，非零小额占比显示 `<1%`。柱状图加高，日文评语中的“詩音”保持在一行。
- 用户已确认三语布局。单模型、无额度峰值、英文最长名称组合的合成截图在 `build/model-breakdown/`。周报、体力界面和三语文案相关测试共 153 项通过。下一步是在合并前跑全仓测试。本分支仅做本地提交。
- 在 `62c96ec` 之后单独调整柱状图：柱宽 52 px、圆角半径 6 px，常规预览最高柱从 181 px 降至 145 px，增加标题、评语和页脚附近的间距。重出六张截图，153 项相关测试复跑通过。

### 2026-11-23 诗音 3.1.0 · 本地发布准备

- `master` 以 `--no-ff` 将 `feature/task-chips` 的 `48f6181` 合入 `c9d7da4`，`a1ddf3d` 将应用、三语 README 下载名及测试更新至 3.1.0。EXE 版本资源由构建脚本生成。
- 首轮全仓测试 3020 通过、11 跳过、1 失败。V3 换边帧耗时 41.03 ms，超过 40 ms 门槛。专项重跑 33 项通过，随后将上次失败项排在最前重跑全仓，3021 通过、11 跳过、2 条 Pillow 弃用警告，耗时 41 分 51 秒，退出码 0。日志在 `build/pytest-310-full-retry.log`。
- `dist/Shion` 共 407 个文件、168,828,546 字节。发布 ZIP `dist/Shion-3.1.0-win64.zip` 为 75,066,639 字节，包内文件逐一校验。隔离 `bundle_smoke` 127 项通过，保留原生窗口启动和正常退出检查，本次跳过内存采样。
- 三语发布说明在 `build/release-notes-3.1.0.md`。替换器在 `build/v310-release-20261123/start_replacer.cmd`，仅做语法检查，尚未执行。Git 已注销 `shion-chips`，扫描未发现 reparse point。旧 worktree 的 37 个验收文件已归档至 `build/chips/` 并核对哈希。

### 2026-11-23 多任务标签阶段 3 · 验收通过

- 阶段 2 已本地提交为 `f4f7cc9`，静止定位与四档避让等 146 项回归通过。
- 标签和展开列表支持点掉完成项、全部清除以及关闭计划待确认。授权和检查点标签前移现有面板，授权请求仍按队列顺序展示。Claude 聊天和 ChatGPT 的等待项提示去对应客户端查看。
- 授权面板默认显示三语操作说明，多会话时标题显示队首所属会话。详情展示原始工具名和 hook 已发送的 `detail`。`/permission/open` 继续使用现有字段，隐私模式保留既有授权内容范围，会话标题使用编号。
- 11-23 真机反馈后，工作标签优先显示本会话的工具动作和目标，工具结束后回到本轮提示词摘要。悬停可看会话名和完整文字。隐私模式清除并隐藏这些内容。
- Bash 和 PowerShell 的授权主区域始终显示 hook 已发送的完整文本，长文本可滚动。上方给出可识别操作的摘要，或标明来源的 Claude 说明。真机截图中的两段文件查找分别说明目录、匹配条件、深度和条数。常见删除、格式化、改写 Git 历史或下载后执行的命令会显示独立的红色风险提醒。
- 11-23 用户确认阶段 3 真机复验通过。全仓 pytest 退出码 0，3022 项通过、10 项跳过，耗时 49 分 51 秒。两条警告均来自既有截图测试中的 Pillow `Image.getdata()` 弃用提示。日志在忽略的 `build/chips/stage3-full.log`；测试用的虚拟环境和原图联接均已解除。
- 规格和三语 README 已更新任务标签与授权面板说明，三份 README 共用一张合成截图。本阶段在 `feature/task-chips` 本地提交，不推送。

### 2026-11-19 多任务标签阶段 2 · 真机反馈修复

- 标签按角色和家具的可见边界摆放，目标间距 10 逻辑像素。工作中使用较大的蓝点，完成使用绿色勾。四档尺寸分别检查站姿、睡床和趴桌在两侧的间距、实际可见区域与点击遮罩。
- 旧 hook 没有会话 ID 时用空字符串登记 `_end_pending`。收到 `work_stopped` 或 `pause_timeout` 后跟来的 `stop` 会消耗这个标记，不生成完成标签，也不增加本地和周报任务计数。下一轮自然结束仍正常计数。测试覆盖省略 ID 和显式空 ID。
- 真机反馈发现完成时诗音跳跃会带动标签晃动。标签改用窗口位置和静止的角色、家具轮廓，暂停提示的避让按整个跳跃范围计算。回归覆盖最后一个任务完成、跳跃中首次出现、呼吸与落地，以及真实窗口移动。
- 用户已同意修复后本地提交并实施阶段 3。修复后的真机复核留给用户。
- 后续候选为多会话检查点面板与台词气泡之间的避让。两者并存时，检查点面板可能盖住气泡。

### 2026-11-18 多任务标签阶段 1 · 汇总层已验收

- 分支 `feature/task-chips` 从本地 `master` 的 `d3c544f` 开出。新增纯 Python 模块 `shion/task_board.py` 和专项测试 `tests/test_task_board.py`。汇总层接收 Claude Code 会话、Claude 聊天通知和 ChatGPT 轮次记录，返回排好序的全部标签、前四项、折叠数和清除入口状态。
- CC 的 `plan_ready` 保留为“计划待确认”，再次工作可恢复，也可点掉。旧 hook 的空会话 ID 统一显示“Claude Code”。诗音主动结束的轮次不记完成。ChatGPT 按会话复用标签，只收到授权请求也提示等待，观察中断或过期后隐藏。
- 完成项仅存内存，三种来源合计最多 8 条。5 个任务显示前 4 个和 `+1`，3 个及以上完成项显示“全部清除”。隐私模式同时处理名称与 tooltip。
- 验证通过 123 项（新增 19 项、相关回归 104 项）。用户已验收计划待确认、点掉后刷新与同会话下一轮、5 项混排折叠的输入输出。复跑时先建忽略的 `build/`，在其中为 pytest 指定独立的临时目录；容量测试在任务仍工作时要持续传入它的会话 ID。
- 下一步是阶段 2（显示与位置），包括控制器接线、设置、三语文案和截图。方案经用户确认后再实施。

### 2026-11-17 V3 转正 / 发布 v3.0.0：计划已批准，进行中（本地提交，不 push）

计划全文：`C:\Users\<user>\.claude\plans\` 下的 v3.0.0 计划（同内容摘要如下）。决策：只留 V3、无切换开关；`PetWindow` 保留为 `V3PetWindow` 父类骨架；周报立绘换 V3 预渲染图；程序图标用 V3 头像重做。一个会话只做一步，标【停点】处必须等用户确认，push 前必须等用户同意。

- [x] R1 内存回升排查与修复（2026-11-17，本地提交，待用户真机验收；验收线改为默认高度 200 ≤260MB；260/320 高约 271/290MB，用户决定不设线、不再压）
  - **测量已完成，未改代码**（真实应用，默认高度 200、DPR1.5、启动 25 秒后 5 次中位数，同一时段交替；数据 `build/v300/ws-r1*/ws.log`，不入库）：S7 末 `b663712` 6 轮 252.7MB（专用 157.4）；`7a74395` 254.1；`35751a3` 252.6；HEAD 6 轮 256.8（专用 161.1）；HEAD 关换边 256.7；HEAD 关 scene 252.8；V2 对照 185MB（与 S7 记录一致，说明机器状态没变）。今天各组离散只有 ±2MB。
  - **结论 1**：不是 S8/S9 回归。S7 末源码今天也是 253MB，S7 记的“223 平均”是 199/197/247/251 两档的平均，今天稳定落在高档；S7 之后只多了 +4MB（scene）。
  - **结论 2（真问题）**：窗口存档位置在屏幕左半时（启动应为右鼓）稳定 **289MB**（+32MB），峰值 304MB。原因：`__init__` 先建左侧 rig/渲染器并排预热，首次 show 才发现该用右侧，再建右侧并丢掉左侧；丢掉时左侧预热任务还在跑，引用到任务结束才放开，之后没有再触发 GC。实验（只在 `build/v300/` 的包装脚本里，未动仓库）：25 秒后手动 `gc.collect()` 回到 254MB；换边瞬间立刻 `gc.collect()` 无效（289MB）。
  - **修复**（用户选“修启动并放宽线”）：①`Prewarmer.close()` 返回还在跑的 future；`_v3_drop_side` 记下它们，`_v3_side_step` 在任务都结束且不在互动时补一次 `gc.collect()`（耗时进 `v3_stats["gc_ms"]`）。②`v3_display.startup_side` + `V3PetWindow(initial_side=…)`：`app.run` 按存档位置先选侧，左半屏启动不再白建左侧；`pick_screen_rect` 从 controller 挪到 `v3_display`（controller 仍可导入）。`SHION_V3_AUTO_SIDE=0` 时忽略提示。
  - **修复后实测**（同法，`ws-r1g/h/i/j`）：200 高右半屏 254.8MB（4 轮）、左半屏 255.8MB（4 轮，修复前 289MB，峰值 304→257MB）；260 高 271MB、320 高 290MB（各 2 轮，左右一致）。`v3_perf` 260@1.5 前后：待机 18.2→19.2FPS/总 CPU 0.54→0.65%，工作 16.4→17.0，捏脸 62.1→62.2FPS/P95 15.0→15.0ms，摸头 60.6→60.9，敲头 60.0→60.7/P95 16.4→16.2ms，都在波动内。
  - **测试**：`tests/test_v3_side.py` 新增 13 项（startup_side、窗口宽度估算 ×4 高度、右提示只加载右侧、错提示被纠正、无提示/关换边、`close()` 返回值、GC 只做一次且等任务和互动、释放后弱引用已死）；该文件 32 passed。全仓 `-X faulthandler`：**1 failed、2996 passed、9 skipped**（24 分 41 秒，日志 `build/v300/r1-full.log`）；唯一失败 `test_install_hooks.py::test_corrupt_json_not_touched` 与本次无关：它的子进程用 GBK 解码输出，后台 PowerShell 管道里 stderr 为 None；单独跑和不带本次改动都 11 passed。
  - **踩坑**：①PowerShell 5.1 读无 BOM 的 UTF-8 脚本时，中文注释可能吞掉换行，把下一行变成注释；脚本注释写纯 ASCII。②Git Bash 的 `sed` 替换里写 Windows 路径会把 ``、`` 当转义；改用 Python 或正斜线。③丢弃一侧后立刻 `gc.collect()` 没用（后台任务还拿着引用），要等任务结束。④`Out-File -Encoding utf8` 的日志要用 `utf-8-sig` 读。
  - **分项**（`probe_mem.py`、`tools.v3_mem`）：`import scipy.ndimage` 约 +27～41MB 工作集（连带加载 linalg/sparse/special，共 198 个模块；仅 `scipy.linalg` 单独就 +23MB，无法只拿 ndimage）；单侧 Rig 加载后保留约 28MB、Renderer 约 17MB；rig.images 12.3MB、pink_cleanup 4.3MB、expression_plates 3.2MB 是最大几项；V3 比 V2 多 68MB（专用多 59MB）。运行期用到的 ndimage 函数只有 8 个：map_coordinates、gaussian_filter、distance_transform_edt、binary_dilation/closing/opening、label、zoom。
- [x] R2 默认 V3、删 `--renderer`、删 V2 专用画图代码与测试（2026-11-17，本地提交；用户源码真机验收通过）
  - **提交**：`ddf2605` 默认 V3；`35c4f00` 取证记录；`be12240` 测试迁移；本步删除提交见 `git log`。开始删除前打了本地标签 `pre-r2-delete`（指向 `35c4f00`）。清单 `build/v300/r2/R2a-清单.md` 用户已确认，按用户的 5 条修正执行：①`DRAG_FRAME_SECONDS` / `DRAG_MIN_FRAME_SECONDS` 被 `DragPlayback` 用，保留，其余常量逐个重新核对（含文件内部引用）；②父类 `_hit_zone` 先简化成只返回 outside / body，再删 `HEAD_FRAC` / `CHEEK_BOTTOM_FRAC` / `BELLY_*`；③删 `_belly_mode` 后 `mouseMoveEvent` 阈内改为无条件 return，专测 `test_pet_window.py::test_base_press_move_within_threshold_is_not_a_drag`；④`stop_motion` 整体改写为只剩 `_jump_start` / `_jump_offset` 归零和 `_refresh`；⑤每删一项测试都写明 V3 下的覆盖（`build/v300/r2/test-migration.md`）。
  - **代码**：`pet_window.py` 952 → 约 580 行，只剩窗口骨架（拖动 / 慢放 / 甩出下落 / 夹边 / `set_height` / 暂停标签 / 小跳），`_load_sprites` / `_draw_sprite` / `_mask_for` / `_refresh` / `_sync_sleep_z` 变成留给 V3 的接口（`PetWindow` 不能单独实例化）；删掉 V2 贴图与帧序列、动作边界淡化、遮罩缓存、V2 手势（捏脸 / 肚子 / 摸头区）、`_pose`、`_tickle*`、`_jump_framed`。`behavior.py` 删 `TickleGesture`、`jump_sample` 和只服务它们的常量（`JUMP_HEIGHT` 留作 `MARGIN_TOP`，`DragPlayback` 等留）。控制器里 `hasattr(w, "knocked")` / `getattr(window, "lifting")` 改成直接使用。`tools/process_sheets.py` 与 `tests/test_process_sheets.py` 删除；`tools/v3_perf.py` 的 V2 窗口分支删除（`results.jsonl` 里的 V2 行留作对照基线）；`tools/process_sprites.py` 留到 R3 与 V2 精灵图一起删。
  - **`--snapshot` 参数**：删 `--cheek` / `--tickle` / `--drag` / `--weight-shift` / `--desk-blink` / `--renderer`（argparse 拒绝）；新增 `--gesture pinch|pat|knock|tickle|lift`（让真实窗口的 V3 动画器按 `v3proto` 的确定性输入走到第 `--at` 秒）和 `--side left|right`（不自动换边）。截图模式下 V3 预热改在当前线程内联完成（`v3_prewarm.InlineExecutor`），否则手势素材还没预热好就截了、几个手势会出同一张图；`tools/make_media.py` 同样用它。
  - **两处产品代码小改（为了让同种子可重复）**：V3 窗口的发丝轻摆原来用不带种子的随机数，现在给了 `rng`（截图 / 配图的固定种子）时由它决定（不消耗 `rng`，别处随机序列不变）；`make_media` 的批次因此逐字节可重复，但整套配图因预热内联变慢，一批约 2 分钟（`test_native_full_batches…` 约 6.5 分钟，已把超时放宽到 600 秒）。
  - **测试迁移**：迁移前 3016 项 → 现在 2895 项左右。**删除 135 项**（含 `test_process_sheets` 14 项，随工具删除；其中 7 项以同名改写后的新名字重新加入）、**改写 90 项**（同一条目 ID，正文或参数有改动，名单 `rewritten-ids.txt`）、**新增 14 项**（`test_v3_default.py` 另 8 项含已删参数拒绝、`--gesture` / `--side` 在新进程里互不相同；基类拖动阈值 1 项；`test_touch_actions.py` 4 项；`test_frame_sequences.py` 1 项）。每项删除对应的 V3 覆盖见 `test-migration.md`。
  - **验证**：全仓 `-X faulthandler`（日志 `build/v300/r2/full.log`）：9 failed、2877 passed、9 skipped，35 分 51 秒；9 项里 3 项是真问题已修（`test_idle_life` 的 `--weight-shift`、`test_sleep_motion` 的 `--desk-blink`、`test_v3_gestures` 里给只读属性 `lifting` 赋值），其余 5 项（`test_v3_gestures` 的 lift 裁剪 [320]、两项预热锁 / 未算完补丁、`test_server` 的一条令牌拒绝路由）是满载偶发，单独复跑全过，与 R1 记录的同类时序偶发一致。修完后相关 12 个文件复跑 556 passed、4 skipped；媒体 / 预热 / 换边 / 内存测试复跑见 `build/v300/r2/media-rerun.log`。离屏隔离启动冒烟 14 秒：无报错，约 10 秒时说出首次“捏着脸颊往上提”提示。**没有在真实窗口里验过**，见下方验收项。
  - **留给 R6 / 之后**：`docs/spec.md` 第 40～48 行仍写 `assets/sprites/`、`process_sprites.py`、`process_sheets.py` 的 V2 素材流程，CLAUDE.md / README“从源码运行”里提到 `process_sprites.py` 的句子（R3 / R6 一起改）；hero.gif 里强塞的 V2 眨眼对 V3 无效（`make_media.hero_frames` 里的 `_blinks`），重新生成配图时要用 V3 自己的眨眼；`JUMP_HEIGHT=45` 只用于顶部留白，窗口留边是否收小是候选（会改窗口尺寸，本版没动）；“把 sprite 命名改掉 / `v3proto` 并入 `shion` / V3 并回 `PetWindow`”按总计划 C 类仍不做。
  - **踩坑**：①Qt 回调（`paintEvent`、`enterEvent`、`contextMenuEvent`）离屏测试里次数为 0 但真实窗口会调，不能按“0 次”删；②引用搜索用 PCRE 边界，别用 `\b`（`_v3_pose` 会被当成 `_pose`）；③同一进程里“互不相同”的测试会被热缓存骗过，V3 的后台预热让截图要在新进程里验；④`SwayEnvelope` 默认无种子导致同种子的整条时间线都不可重复；⑤`behavior.py` 删除脚本里 `"JUMP_DURATION" not in s` 会被 `LEGACY_JUMP_DURATION` 误伤；⑥bash 里用 here-doc 写带中文和引号的长脚本容易整段失败，改用 Write 工具写文件再运行；⑦不要在改动中途 `git stash`（这次手快 stash 又 pop 过一次，没丢东西，但很危险）。
  - **真机验收项（用户已确认没问题）**（源码运行，在 worktree 里 `.\.venv\Scripts\python -m shion`；主目录 `claude pet` 是 v2.2 分支，别在那里启动）：启动默认就是 V3（无参数）；捏脸 / 拎起 / 摸头 / 敲头 / 挠痒；落地、夹边、慢放停留；右键菜单、各类面板位置、暂停标签；左半屏存档位置启动直接是右鼓；`--snapshot` 新参数的截图（见 `build/v300/r2/shots/`）。
  - **下一步**：R3 周报立绘与图标换 V3，随后删 V2 精灵 PNG 与 `tools/process_sprites.py`（【停点 R3】）。
- [x] R3 周报立绘与图标换 V3，随后删 V2 精灵 PNG 与 `tools/process_sprites.py`（2026-11-17，本地提交，停在【停点 R3】等用户看图确认；不满意可回退本提交）
  - **周报**：新增 `tools/v3_weekly_sprites.py`（`Rig.rest(表情)` + collapse scene 角色层，透明、裁到可见范围、高 860），生成 `assets/weekly/` 7 张（idle→neutral，happy/done/cheer→happy，yawn，slump→tired，collapse）；`weekly_ui.py` 改读 `assets/weekly/`；`weekly_titles.json` 不变；`Shion.spec` 加了一行打包 `assets/weekly`（R4 还要整体收 V3 素材）。三语预览在 `build/v300/r3/weekly-{zh,en,ja}.png`。
  - **图标**：`tools/make_icon.py` 改为从 V3 neutral 静止图按 `v3_scene.standing_head_box()` 裁头部，重出 5 个尺寸、`shion.ico`、`docs/images/icon-preview.png`。
  - **删除**：`assets/sprites/` 顶层 43 张 V2 精灵（留 `fx_z.png`）、`tools/process_sprites.py`。CLAUDE.md、spec“素材”章节已同步；三语 README“从源码运行”里提到 `process_sprites.py` 的句子留到 R6。
  - **测试**：`test_weekly`、`test_release`（改验 rig.json 不被改动）、`test_stamina_ui`（改验周报立绘）已迁移。全仓 `-X faulthandler`：1 failed、2885 passed、9 skipped（35 分钟，日志 `build/v300/r3/full.log`）；唯一失败 `test_interrupt::test_find_cc_process_on_this_machine_matches_claude_pid` 依赖运行环境里的 Claude 进程，单独复跑该文件 84 passed，与本步无关。
  - **踩坑**：命令里误带 `git stash`，立刻 `stash pop` 恢复，无丢失（V2 精灵删除由已暂存变成未暂存，不影响结果）。
  - **下一步**：用户确认周报与图标后做 R4 打包。
- [x] R4 打包（2026-11-17，本地提交，停在 R4 结果给用户过目；THIRD_PARTY_NOTICES 待用户看）
  - **取证**（`tools/v3_runtime_trace.py`，新进程里跑 16 状态×两侧、5 手势×两侧、周报三语 + 每个称号立绘、图标）：用 `sys.addaudithook` 的 open 事件加 QImage / QPixmap / QIcon 子类（记录路径构造与 load / addFile，Qt 在 C++ 里读的 `fx_z.png`、周报立绘、图标都抓到了）。运行期读 176 个 assets 文件，与 spec 清单（175 个 + `weekly_titles.json` 由别处收）逐项相等。运行期**不读**：`parts/`、`parts_map.json`、`sources.json`、`scene_map.json`、整脸源图 `expr_<表情>.png`（7 张，rig.json 的 `expression_sources` 只记来源）、旧 `pink_cleanup.png`（实际用 `manual_reference_patch.png`），都不收。清单只在 `tools/v3_bundle_files.py` 一处，spec / 测试 / smoke 共用。`tests/test_v3_runtime_files.py` 6 项，约 4.5 分钟。
  - **scipy 裁剪**：不逐条试。全状态运行后 sys.modules 里实际加载的 scipy 模块共 198 个，只落在 `_lib / linalg / ndimage / sparse / special`（清单 `build/v300/r4/trace.json`，不入库）；`cluster constants datasets differentiate fft fftpack integrate interpolate io misc odr optimize signal spatial stats` 15 个从未加载的子包加入 excludes，测试断言排除项与已加载模块不重叠。Pillow 只加载了 PNG 插件，排除 `_avif / _webp / _imagingtk / ImageTk`（`_avif` 一个就近 8 MB）。依赖固定为 scipy 1.15.3 / pillow 12.3.0，`build.py` 的 versions 报告加上这两项。`THIRD_PARTY_NOTICES.md` 追加 SciPy、Pillow 全文（取自 dist-info，各 47 KB / 78 KB）。
  - **自检**：`shion.exe --self-check-v3`（`shion/bundle_check_v3.py`）冻结 exe 里 29 项：16 状态渲染非空、捏脸帧与静止不同且动画器姿态拉伸 >30 像素、松手 6 秒后回弹 <1 像素、左右 neutral 不同且可见高度 / 脚底一致、`_v3_drop_side` 后 `_RIGS` 不含旧侧、bed / desk / collapse 三个 scene 真载入且窗口宽度符合公式（desk 比站姿窄所以不变宽，collapse 同宽，只有 bed 加宽 132→158）。`bundle_smoke` 新增：素材清单反查（包内 assets/sprites + weekly = 清单 175 个；无 V2 精灵 / raw / parts；无 tests / build / .venv）、V3 截图（`--gesture pinch`、`--side right`，desk 去掉 `--desk-blink`）、真实窗口隔离启动（独立 HOME / 数据目录 / 端口 / 单实例名，原生平台，约 30 秒在桌面上显示诗音）：25 秒后取 5 次工作集中位数，再对所有线程投 `WM_QUIT` 走正常退出路径，要求退出码 0、`shion.log` 无 Traceback / ERROR、存档已写；另核对真实 `~/.claude/settings.json` 哈希前后不变。
  - **结果**（两次构建，日志 `build/v300/r4/build{1,2}.log`、`bundle-report-*.json`、`size-report-*.json`）：126 项检查全过。第一次（只改 scipy）177.08 MB / 410 文件、ZIP 79,575,691 字节；第二次（再去掉 Pillow 三个扩展）**168.75 MB / 407 文件、ZIP 75,028,566 字节**（SHA-256 `c3d56c01…e1af1814`，注意 ZIP 文件名仍是 2.2.0，R6 才改版本号）。**仍超过 150 MB**（build.py 的提示线）：大头是两份 OpenBLAS（numpy.libs 20.4 MB + scipy.libs 20.2 MB，各自随 wheel 带，不能删）、Qt 51.5 MB、scipy 27.1 MB、V3 素材 17.8 MB。未再往下裁。
  - **体积对比**：

    | | v2.2.0 | v3.0.0（R4） |
    |---|---|---|
    | ZIP | 46,380,724 字节 | 75,028,566 字节 |
    | 解压目录 | 105.75 MB / 230 文件 | 168.75 MB / 407 文件 |
    | 新增最大 | — | numpy.libs OpenBLAS 20.4 MB（numpy 自带，非新增）、scipy.libs OpenBLAS 20.2 MB、scipy 27.1 MB、assets 17.8 MB（V3 素材 +17 MB，V2 精灵 −8 MB）、numpy / PIL 变大 |

    （推算，未逐项对 v2.2.0 目录实测：numpy 2.2.6 的 wheel 本来就带 numpy.libs 的 OpenBLAS，净新增主要是 scipy 27.1 + scipy.libs 20.2 MB、V3 素材按总计划估算净增约 9 MB。）
  - **打包版工作集**（原生窗口隔离启动，启动 25 秒后 5 次中位数）：第一次构建 221.8 MB（峰值 254.2 MB）、第二次 226.4 MB（峰值 255.1 MB），都低于 260 MB；对照源码 R1 同法 254.8 MB。专用内存（`PrivateUsage`，是提交量不是常驻）约 1.7 GB 不作比较。两次差别在噪声内，不是裁剪造成。
  - **全仓测试**（`-X faulthandler`，日志 `build/v300/r4/full.log`）：**2892 passed、9 skipped、2 条既有 Pillow 弃用警告，退出码 0**（43 分钟，无崩溃输出）。
  - **踩坑**：①待机的呼吸 / 眨眼本身让相邻两帧差约一万像素，“捏脸回弹”只能用动画器的姿态判断，帧差只做兜底；②捏脸回弹的弹簧积分一步跳 6 秒不收敛，要按 0.1 秒一步走；③desk scene 比站姿窄，窗口宽度检查要按 `extra_half_width` 公式，不能写“一律变宽”；④`PostThreadMessageW(WM_QUIT)` 能让 Qt 走 `app.quit`，是外部触发正常退出的办法（诗音没有别的外部退出入口）；⑤`bundle_smoke` 的 `isolated_environment` 已有唯一的 `SHION_INSTANCE_NAME`（互斥锁和管道名）与 `SHION_PORT`、隔离 APPDATA / CLAUDE_CONFIG_DIR，所以和正在用的 Shion-dev 不会冲突；单实例第二个进程只是直接退出，不转发任何东西。
  - **留下的问题**：①NumPy 已随 v2.2.0 分发，但 `THIRD_PARTY_NOTICES.md` 里没有它的许可，这次没加（范围外），建议 R6 补；②包还是 168 MB，若要再瘦只能动 Qt 或二选一 OpenBLAS，风险大，没做；③spec 里 `datas` 还带 `assets/icon` 的 `*.png`（icon 目录文件都被运行时读，已由取证确认）。
  - **下一步**：用户过目 THIRD_PARTY_NOTICES 与体积表后进 R5 reviewer 审查。
- [x] R5 reviewer 审查（2026-11-18，本地提交，停在【停点 R5】等用户确认）
  - **审查**：`reviewer` 子代理审 `master..HEAD`（重点 R1–R4）。**无严重问题**；中等 1、轻微 5，其余是文档措辞。死引用（AST 扫 `shion/ tools/ hooks/ tests/`）、`PetWindow` 无非 V3 实例化路径、打包清单三处共用一份、换边 / GC / 预热器关闭、`hooks/` `server.py` `loopback.py` `chat_mcp.py` `hooks_config.py` 相对 master 零改动、隐私 grep 都没问题；SciPy / Pillow 许可齐全，NumPy 缺（R6 补）。
  - **用户选择全修 1～6**（计划已批准）：①`bundle_smoke` 没隔离 ChatGPT 观察端口（47614 写死）：`credentials()` 只在**首次新建**文件时读 `SHION_OBSERVER_PORT`（1024～65535 整数，否则 47614；已有文件不受影响），`isolated_environment` 给每个隔离环境一个独立端口，并新增检查 `live-observer-port-isolated`，spec 补一句；②`isolated_environment` 把 `CODEX_HOME` 设成隔离目录；③`live-log-clean` 改成 `log_errors()` 按级别字段匹配（正文里带 “ERROR” 的 INFO 行不再误报）；④`InlineExecutor` 改 `except Exception`；⑤`closeEvent` 先 `_v3_cancel_side()`；⑥周报立绘缺失记 warning。每项都补了测试（新增 `tests/test_bundle_smoke_env.py`，其余加进现有文件）。
  - **测试**：相关 5 个文件 158 passed；全仓 `-X faulthandler`（`build/v300/r5/full.log`，44 分 48 秒）2891 passed、9 skipped、1 failed、6 errors，**原因都不是本次改动**：6 个 errors 是 worktree 里没有 gitignored 的 `assets/sprites/raw`（临时建 junction 后 `test_v3_mirror` 全过）；1 个 failed 是 `test_install_hooks.py::test_corrupt_json_not_touched`，子进程输出用 `text=True` 按 gbk 解码，读线程偶发 `UnicodeDecodeError` 使 `stderr` 为 None，单独复跑 3 次、与 mirror 组合复跑都过（偶发，未修，hooks 相关代码未动）。
  - **留给 R6 的文档措辞**：`docs/spec.md` 第 25、731 行仍写 `tools/process_sprites.py`；三语 README 第 224 行“`process_sprites.py` 需要未公开原图”；`docs/v3-integration-plan.md` 第 17、74 行的 `--renderer v3` / “默认仍为旧版”；CLAUDE.md 与 spec 的“12 张精灵图”；NumPy 许可补进 `THIRD_PARTY_NOTICES.md`。
  - **踩坑**：worktree 没有 `.venv` 和 `assets/sprites/raw`，跑全仓要临时建 junction，任务结束前单独解除；`test_install_hooks` 的 gbk 偶发是候选的测试修复（给 `run_script` 加 `encoding='utf-8'`）。
  - **下一步**：用户确认 R5 后做 R6（版本 3.0.0、README 三语、spec / CLAUDE.md、V3 配图与 hero.gif、发布说明）。
- [x] R6 版本 3.0.0、README 三语、spec/CLAUDE.md、V3 配图与 hero.gif、发布说明——【停点 R6a 已过、R6b 待用户过目】拆成两个会话
  - **R6a（2026-11-18，本地提交，停在【停点 R6a】等用户看图；不满意可回退本提交）**
    - **前置小提交** `842f34c`：`test_install_hooks.run_script` 按 UTF-8 解码并给子进程设 `PYTHONIOENCODING`（修 gbk 偶发）；`test_v3_mirror` 的 `painting` fixture 在 `assets/sprites/raw` 缺失时 `pytest.skip` 并写明原因（raw 不进公开仓库，别人克隆后不会报错）。
    - **版本**：`shion/__init__.py` → 3.0.0；`test_release`（版本、ZIP 名 `Shion-3.0.0-win64.zip`、exe 版本资源 3.0.0.0）、`test_windowing` 断言同步。exe 版本资源由 `tools/build.py` 从 `__version__` 生成，没手改。
    - **文档**：spec 的 V3 章节标题改“v3.0.0 发布”，新增“v3.0.0 打包版”一条（168.75 MB / 407 文件 / ZIP 75,028,566 字节、素材清单、scipy / Pillow 裁剪、打包版工作集约 222～226 MB、自检与烟测）；目录树去掉 `process_sprites.py`；V2 的“程序动画”章节加“V3 起仅作历史记录”；开发步骤里的 `process_sprites.py` 加注“已删除”。`docs/v3-integration-plan.md` 顶部标注已完成、`--renderer` 已删。CLAUDE.md 在 R2/R3 已改成 V3 说法，本次核对无需再改。
    - **配图**（`tools/make_media.py`，种子 42、同步预热，两次生成与独立进程 CLI 逐字节一致）：`hero.gif` 重写为 5 秒 / 100 帧（编码后相同帧合并成 95 帧，总时长 5000 ms）：V3 自己的眨眼 → 捏左脸拉开 / 松手回弹 → 摸头冒爱心 → 抱电脑点头 → 开心小跳 → 淡回第一帧，首尾逐字节一致；输入全走真实窗口的动画器（`press / drag / release / stroke_head`），不再强塞 V2 的眨眼。新增 `pinch.png`、`lift.png`、`working.png`、`side.png`（左右鼓并排）；其余 12 张沿用原函数用 V3 重出。`menu-*.png` 只是菜单截图、图里没有诗音，没重出；`icon-preview.png` R3 已重出。
    - **体积**：`hero.gif` 1,975,678 字节（上限 2,000,000，**余量只有约 2.4%**，以后再加内容要先降色或删段）；静态图 55～72 KB，周报 183～193 KB，体力 102～106 KB；17 张共 3,498,762 字节，连 menu / icon 目录总计 3,969,483（上限 6,000,000）。逐帧差异曲线显示每一段都有动作；画面本身我按规矩没打开，等用户看。
    - **与计划不同**：①`working.png` 没带工作气泡——`--snapshot` 的气泡合成只支持 1x，配图是 2x；②hero 从 4 秒 / 80 帧改为 5 秒 / 100 帧（四段动作 4 秒放不下），`GIF_DURATION_MS` 随帧数算，校验和测试同步；③`pil_image` 现在也接受 PIL 图（`side.png` 先在 PIL 里并排）。
    - **测试**：`test_make_media`（含原生整批 + 独立进程 CLI 逐字节比对，约 8 分钟）、`test_release`、`test_windowing`、`test_v3_default` 全过（先 77 passed、1 skipped、2 failed，两项是硬编码的“13 张”“版本 2.2”，已改，复跑通过）。没跑全仓（只改了版本号、文档和媒体工具，全仓留到 R6b 末尾）。
    - **R6a 修订（用户看图后，hero / pinch / working 通过，改两张）**：①`lift.png`：整体离地 `LIFT_GAP`（80 像素 @2x），地面处加淡影子（`lift_image()`，窗口移动不在截图里，所以在配图里补）；②`side` 改按语言出三张 `side.{zh,en,ja}.png`（`side.png` 删除，`NAMES` 17→19）：左格 = “在屏幕左边”（右脸颊鼓）、右格 = “在屏幕右边”（左脸颊鼓），下方各有标签，箭头从两格之间指向鼓起一侧的外轮廓。箭头位置由 rig 坐标 `(325,586)` / `(543,586)` 经 `cheek_pixel()` 换算，并断言脸颊点落在人物外框内；两个箭头尾巴之间留 48 像素空隙（第一版长度 80 会在中间连成一条线，已缩到 54）。测试加 2 项几何断言（离地有整行透明 + 影子半透明；轮廓边缘在鼓起一侧、箭头不重叠），三语标签用 `SIDE_LABELS` 文字是否不同判断（测试用 qapp 没有固定字体，中日缺字都是方块）。其余 15 张与上一版逐字节一致；19 张共 3,663,341 字节，连 menu / icon 总计 4,134,062（上限 6,000,000）。
  - **R6b（2026-11-18，本地提交，停在【停点 R6b】等用户过目三语 README 与发布说明）**
    - **三语 README**（`README.md` / `.zh.md` / `.ja.md`，结构逐段对齐：标题 22、行数 268、引用图片集合一致、无缺图）：开头 hero 说明与“她是谁”补纸偶立绘；“日常互动”改成 V3（捏脸、**只能捏着脸往上提来拎起**、敲头、挠肚子、换边、抱电脑、休息姿势）并加 pinch / lift / working / `side.{lang}` 四张图；体力一档补累瘫姿势；使用方法表改成 V3 手势（拖身体不会动，首次启动约 10 秒提示一次）；系统要求写“下载约 75 MB、解压约 170 MB、内存比 2.x 高、默认大小实测约 225 MB（R4 打包版 5 次中位数 221.8 / 226.4 MB）”，**不写 2.x 的数字**（185 MB 是源码运行值，不可比）；安装改 `Shion-3.0.0-win64.zip` 并加“从旧版升级”（覆盖原文件夹 → Claude Code 和聊天都不用重连；解压到新文件夹 → 两者都要重新连接；确认新版连接正常后可以删除旧文件夹）；已知限制只加两条用户会碰到的（内存更高；睡床 / 趴桌 / 累瘫时不能捏脸和挠痒），**没写** desk 摸头少画帧、scene 缓存挤掉后略卡；从源码运行去掉 `process_sprites.py`；第三方声明句改为 tomlkit / NumPy / SciPy / Pillow。
    - **升级说明的依据**：`tools/hooks_config.py:runtime_command` 打包版写的是 `Path(sys.executable).resolve()`，即 Shion.exe 的绝对路径，聊天联动同样存 exe 绝对路径。读代码确认 `merge()` 先 `remove()` 再追加，`_is_shion` 按文件名 `shion.exe --hook <事件>` 识别、不看目录，所以从新文件夹重新连接是**替换**旧条目、不是追加；新增 `tests/test_connection_config.py::test_reconnect_from_a_new_folder_replaces_the_old_exe_entries` 证明（每个事件恰好一条、都指向新 exe、没有任何地方指向旧 exe、第三方 hook 保留、换文件夹后状态为 stale 再回 connected）。
    - **许可范围核实**：`docs/images/`（含 hero.gif 和全部配图）与 `assets/sprites/`（含 `v3/`）本来就在 CC BY-NC 范围内；**`assets/weekly/`（周报立绘）不在，已补**——三语 README 许可表和说明段、根目录 `LICENSE`、`assets/LICENSE` 的 Scope 段（只加目录名，不改授权条款）。
    - **`THIRD_PARTY_NOTICES.md`**：新增 NumPy 2.2.6 一节，许可全文用脚本逐字取自 `numpy-2.2.6.dist-info/LICENSE.txt`（含其捆绑库的许可），写法同 SciPy / Pillow。
    - **发布说明草稿** `build/release-notes-3.0.0.md`（忽略目录，不入库），三语，体例同 2.2.0：全新外观 / 新互动 / **操作变化（重要）** / 体积与内存 / 已知限制 / 从 2.2.0 升级 / 许可。
    - **测试**：`test_release`、`test_session_labels`、`test_connection_config`（含新增）、`test_connection_ui`、`test_install_hooks` 105 passed；没跑全仓（只改文档、许可和一个测试，全仓留到 R7 打包前）。README 里的相对链接和 docs/images 引用逐个核对存在。
    - **R7 要做**：从本分支提交打包、bundle_smoke、替换 Shion-dev、真机验收（清单见总计划）；README / 发布说明里的“约 225 MB”要用打包版验收的内存数字再核一遍。
- [x] R7 打包版真机验收（exe）与替换 Shion-dev——【停点 R7 已过】（2026-11-18，替换、实测完成，用户在 exe 上逐项验收全部通过）
  - **构建**（从 `d5df896`，证据在忽略目录 `build/v300/r7/`）：全仓 `-X faulthandler` **2895 passed、15 skipped（9 个原有 + 6 个缺 `raw` 的 mirror）、0 failed**，46 分 40 秒；`tools/build.py` 127 项检查全过（R4 是 126，新增 `live-observer-port-isolated`），407 文件 / 168.80 MB（R4：168.75 MB），ZIP `Shion-3.0.0-win64.zip` 75,044,078 字节（SHA-256 `db5f7428…55fa84`），`Shion.exe` SHA-256 `9bb960b9…a206c`，版本资源 3.0.0。烟测（Observer stdio / 聊天 MCP）通过，Observer 响应与上次替换逐字相同，隔离目录零写入。
  - **向下兼容**（隔离数据目录，`compat.py`）：3.0.0 读真实存档副本并正常退出后，2.2.0 读同一份目录并正常退出，两次退出码都是 0、stderr 为空、日志无 ERROR；关键字段（窗口位置、语言、连接设置、schema 等）不变，好感度只按陪伴时间增长 1103→1105（判据是“不减少”）。
  - **替换**（用户在 Claude 之外双击 `start_replacer.cmd`，北京时间约 12:08）：`status.json` complete；两次改名各一次成功，没有结束任何进程；`Shion-dev` 与构建产物逐文件一致（407 个）；旧 2.2.0 包完整保留为 `D:\desktop	ools\Shion-dev-before-3.0.0-20261118`（230 个文件，exe `9d79dc04…`）；配置哈希前后不变；`v2_scheduler_enabled=false`、`claude_link_enabled=true` 不变；ZIP 未动。**替换前存档备份**在 `D:\desktopackup\Shion-appdata-before-3.0.0-20261118`（仓库之外，逐文件哈希核对，旁边有 `rollback-to-2.2.0.md`：改名 `Shion-dev` ↔ 备份目录、必要时覆盖恢复存档，连接路径不变所以不用重连）。
  - **打包版内存 / CPU 实测**（`measure.py`，隔离 HOME / APPDATA / CODEX_HOME / 实例名 / 端口，存档副本里 `connection_prompt` 已是 skipped，所以没有连接对话框；真实 `~/.claude/settings.json`、Codex、Claude 桌面版配置前后哈希不变）：4 轮工作集 222.7 / 225.3 / 225.9 / 228.0，**平均 225.5 MB**（验收线 ≤260），峰值约 255～257 MB；待机总 CPU 最高 0.69%、工作中最高 0.51%（验收线 ≤3%）；每轮正常退出码 0、日志无 ERROR。README / 发布说明写的“约 225 MB”吻合。
  - **踩坑**：①生成 `.cmd` 时用了非原始字符串，`  ` 被当成转义写进文件，替换器第一次没启动（Shion-dev 没被动过）；重写后对所有脚本扫描控制字符，并用 `check_path` / 哈希 / 配置基线做了不启动 runner 的前置校验。**以后生成含 Windows 路径的脚本一律用 Write 工具，不用字符串转义拼。**②`compat.py` 第一次传相对 `--out`，`CODEX_HOME` 成了相对路径，应用按设计拒绝启动（`CODEX_HOME must be absolute`）；传绝对路径即可。③替换器的“配置自 prepare 起不变”检查因 `~/.codex/config.toml` 在 11:59:52 被改（我的命令都用隔离目录，Codex 沙箱服务在运行，`hooks.json` 没变，判断是 Codex 应用自己改写）而不通过；重新记录基线后通过，旧基线留作 `config-task-start.before-refresh.json`，替换前后的配置核对仍由替换器自己完成。**④用户存档里 `v3_lift_hint_shown` 已为 True**，真实存档上看不到“首次约 10 秒提示”；用 `hint-test.cmd`（存档副本去掉该标记、隔离数据目录和端口）验证。⑤开机自启项当前未设置（注册表无 `Shion` 值），验收时要先在设置里开启。
  - **用户逐项验收**（exe 在 `D:\desktop	ools\Shion-dev`；2026-11-18 全部通过）：
    - [x] 升级：沿用现有存档启动不报错，位置、大小、好感度、语言都在；首次提示用 `hint-test.cmd` 验（约 10 秒出现一次，重启后不再出现）
    - [x] 四档尺寸 160 / 200 / 260 / 320：切换后脚底不动、立绘清晰、气泡 / 菜单 / 面板位置正确
    - [x] DPR 1 与 1.5：不糊、不裁边，点穿区域贴合轮廓
    - [x] 捏脸：左右拉、松手回弹；10 秒内第 3 次起换台词
    - [x] 拎起：只有捏脸往上提能挪；慢放原地停，快甩或放任务栏会落下压扁；来回晃会晕；在别处拖会提示
    - [x] 摸头 / 敲头 / 挠痒
    - [x] 抱电脑（CC 工作时；此时捏脸 / 摸头正常）
    - [x] 换边：拎到另一半屏幕放下，眨眼换边“啵”一下；右侧同样能捏能拎
    - [x] 睡床 / 趴桌 / 累瘫：菜单“去睡觉”“趴一会儿”与体力 3 档；小弹跳不叠影；家具点得穿；摸头敲头有反应；拎起立刻回站姿
    - [x] 聊天联动与 CC 遥控照常：CC 工作显示、同意 / 否决、暂停 / 继续 / 中断、反馈；Claude 桌面版聊天 working / need_input / done；只有聊天工作时遥控置灰
    - [x] 升级连接：原文件夹覆盖的 Shion-dev 不需要重连（验证 README 的升级说明）
    - [x] 周报卡片是 V3 立绘，保存 / 复制正常
    - [x] 任务栏、托盘、exe 文件图标都是新头像
    - [x] 开机自启动在重启后仍能拉起诗音（先在设置里开启；注册表值应指向 `D:\desktop	ools\Shion-dev\Shion.exe`）
    - [x] 退出：菜单退出干净，无报错弹窗、无残留进程
  - **后续候选（本次不处理）**：OpenBLAS 专用内存约 1694 MB，留待之后评估与削减。
- [x] R8 推送前审查、合并 master、标签、Release——【停点 R8a 已过】（2026-11-18，用户同意后推送并发布）
  - **推送前审查**（范围 `HEAD --not --remotes=origin`，50 个提交，推送时含 `5ec67ca`）：Author / Committer 邮箱全是 noreply，提交信息里只有 `noreply@anthropic.com`；逐提交 `check_private --ref` 50/50 无命中；用户名 / 机器名对完整补丁 0 命中；密钥正则只命中代码标识符（`secrets.token_hex`）和 Pillow 许可文本，手机号 / 证件号正则只命中一个浮点数；出现过的 436 个文件均为代码、测试、文档、台词、精灵图与图标（291 个 png），无字体 / 音频 / 字幕，无 >5 MB 文件，`ls-files -ci` 为空。未装 gitleaks，没用它扫描。
  - **合并**：master 是 `feature/v3-integrate` 的祖先，纯快进（`8ed6de8..5ec67ca`），所以没跑测试；R7 的全仓与内存实测沿用 `d5df896` 上的结果。
  - **推送**（用户同意后）：`git push origin master`（`e974526..5ec67ca`）、`git push origin v3.0.0`（附注标签 `35d547b` → `5ec67ca`，标签作者 noreply）；没推 backup，没用 --all / --mirror / --tags。上次登录过期的问题重现，用户在自己的终端重新登录 gh 后成功。
  - **Release**「Shion 3.0.0」：https://github.com/iLLyaaaaaa/shion/releases/tag/v3.0.0 ，Latest、非草稿、非预发布，发布时间 2026-11-18T09:48:09Z；正文与 `build/release-notes-3.0.0.md` 一致（仅多一个结尾空行）；附件 `Shion-3.0.0-win64.zip` 75,044,078 字节，从公开地址重新下载后 SHA-256 `db5f7428…` 与 R7 验收的包一致。
  - **踩坑**：`gh release create` 带大附件在 2 分钟工具超时里被打断，留下附件不全的**草稿**；用 `gh release upload --clobber`（后台）补传、核对大小后再 `gh release edit --draft=false --latest` 发布。以后大附件的 Release 先后台创建，再核对草稿状态。另：用 Python 文本模式改 progress.md 会把 CRLF 变成 LF，整个文件显示为改动，要用二进制模式保留 CRLF。
  - **收尾清理**：本地旧分支已删（已合并的 13 个用 `-d`）；`feature/ui-menu-refresh`（`b3b40a2`，基于 `c6889c3`）是 10-29 菜单改版的早期尝试，已被 master 的 `provider_menu` 结构取代，删除时未合并（`-D`）。
  - **本地提交，未推送**：这条 R8 记录只在本地 master 提交，等下次有代码改动时一起推。

### 2026-11-16 S9 姿势变体（collapse / bed / desk）：第 5 步测量与文档收尾（本地提交，不 push）

- **做了什么**：第 1 步素材（`tools/v3_scene.py` 把三张整图切块、分出角色与家具，`d5ca2d9`）；第 2～3 步显示（整图 + 呼吸仿射、点穿家具覆盖窗、窗口临时加宽，`98a8dd5`）；第 4 步互动、锚点、睡觉 Z、scene 期间冻结换边，及真机验收后的 4b 修复（`5806319`）；右鼓脸型衔接（`2f6d84d`）；第 5 步（本条）测量工具、测试、文档。S8 第 2 项抱电脑用户 2026-11-16 确认已验收，单独提交 `9af0aaf`。详细设计见 spec“姿势变体 scene（S9）”。
- **改掉的原决定（真机验收后，用户同意）**：①scene 切换由 0.3 秒交叉淡化改为**直接切换 + 小弹跳**（轮廓不同的两张图淡化必然叠影、抽搐）；②垫底由整张场景图改为**只含家具颜色的 under 层**（整图里静止的角色描线就是敲头时没跟着下去的黑边），“角色与家具之间不露透明缝”的要求和测试保留。
- **测量工具**：`tools/v3_mem.py` 加 `scenes` 一节与 `--load-bench N`，`SHION_V3_SCENES=0` 时文件名带 `-noscene`；`tools/v3_perf.py` 加 `parse_scenario`、`state:<名>+knock|pat`、`switch` 场景，结果加 `refresh_max_ms`、`scene_load_ms`。数据与汇总表在忽略目录 `build/v3/integrate/s9/`（`measure.md`、`mem/`、`perf/results.jsonl`、`ws/ws.log`）。
- **测量结果**（真实窗口，DPR1.5，预热 20 秒，scene 开 vs `SHION_V3_SCENES=0`）：三个 scene 图像合计 260@1.5 约 3.5MB；静置总 CPU 0.26–0.38%，单核低于站姿回退；scene 内敲头 61.9 / 54.1 FPS、P95 13.9 / 18.8ms，摸头 P95 11.6ms；idle→bed→desk→collapse 每秒轮换最长一帧 ≤35ms；46 次运行无一次同步载入。
- **已知限制（用户决定记录不处理）**：①真实应用总工作集约 254MB（3 轮：scene 开 253MB、关 255MB，V2 约 185MB），超过 S7 的 230MB 线，与 scene 无关，是 S7（223MB 平均、噪声 ±25MB）之后涨起来的；②缓存被挤掉后同步载入单个 scene 约 250～280ms（目标 ≤80ms），真实运行从未触发（启动后后台载入）；③desk 摸头合成测试 28.5 FPS（量化键不变时少画帧，P95 11.6ms，CPU 低），未在真实窗口逐帧确认；④S8 已知瑕疵（左腮红上缘毛边、dizzy 右侧细竖线、拉伸时鼓包上缘锯齿虚线、右眼右下角被盖一点）仍在，S9 只修了下巴衔接。
- **测试**：新增 `tests/test_v3_perf_scenarios.py`（解析 9 项 + 2 项）、`tests/test_v3_memory.py` 4 项 scene 用例（无 `full` 层、图像合计 ≤4.1MB 预算、缓存不超 `SCENE_CACHE`、`SHION_V3_SCENES=0` 不建缓存不提交后台任务）。全仓（`-X faulthandler`，日志 `build/v3/integrate/s9/full/full.log`）：1 failed、**2985 passed**、9 skipped，24 分 29 秒，无崩溃输出；唯一失败是 `test_v3_side::test_switch_frame_does_not_compose_on_the_main_thread`（满载 40ms 线偶发，S9 4b 末也出现过），单独连跑 3 次都通过。对照 S8 末 2790 passed。
- **踩坑**：①新写的窗口测试必须请求 `qapp` 夹具，否则 `QApplication` 不存在时测试进程直接异常退出（退出码 127、无报错）；②`v3_mem` 离屏时 DPR 实际是 1.0，scene 字节数要按 260@1.5 另量（测试用同口径）；③测量时别并行跑测试，会污染 CPU 数字。
- 下一步：合并到 master 的准备另起计划；候选：真实应用工作集削减、同步载入放后台、S8 已知瑕疵、审查低级问题 7～12、14。

### 2026-11-11 v2.2.0 已发布

- **推送**（用户同意后）：`git push origin master`（`cf58821..e974526`，快进）、`git push origin v2.2.0`（附注标签 `f105f74` → `e974526`，标签作者 noreply）。没有推 backup，没用 --all / --mirror / --tags。第一次推送因 GitHub 登录过期、会话里不能弹出 Git Credential Manager 登录而失败（远端未变）；用户在自己的终端重新登录 gh 后推送成功。
- **推送前审查**（范围 12 个提交 `d4dee9e`…`e974526`）：邮箱全部 noreply，提交信息里只有 `noreply@anthropic.com`；逐提交 `check_private --ref` 12/12 无命中；USERNAME / COMPUTERNAME 对完整补丁（UTF-8 与 UTF-16）、提交信息、路径 0 命中；密钥 / 令牌 / 手机号 / 证件号正则 0 命中（未装 gitleaks）；出现过的 34 个文件均为代码、测试、文档、台词；无 >5 MB 文件，无 build/dist/.venv/raw/音频/字体；`ls-files -ci` 为空；与 `feature/v3-integrate` 共有的 6 个提交都是 V2.2 自身提交，没有 V3 专属提交。审查中发现一个本地提交信息带 BOM（PowerShell `Out-File utf8`），未推送前已 amend 修正；以后提交信息用 Write 工具或 `git commit -m` 写。
- **Release**「Shion 2.2.0」：https://github.com/iLLyaaaaaa/shion/releases/tag/v2.2.0 ，Latest、非草稿、非预发布，发布时间 2026-11-11T11:50:46Z；正文与 `build/release-notes-2.2.0.md` 一致；附件 `Shion-2.2.0-win64.zip` 46,380,724 字节，重新下载后 SHA-256 `c8fe82ad…ca7a62` 与本地一致，公开下载地址返回 200。
- **远端核对**：`ls-remote` 的 master 与标签和本地一致；仓库 Public、默认分支 master；远端文件 268 个，与本地 `ls-tree` 逐个路径和 blob 哈希一致。
- 下一步由用户决定：审查建议 6～13 与“连接前检测 Claude 是否在运行”留作后续候选；V3（`feature/v3-integrate`）另行推进。

### 2026-11-11 v2.2.0 剩余真机验收通过

- 用户在已替换的 Shion-dev 2.2.0 上确认通过：英/日自然触发各一长一短、英日聊天气泡、断开后配置恢复与重新连接。连同 11-08 已通过的项目，V2.2 发布前人工验收全部完成。多 CC 逐个继续仍按日常使用验证（自动化回归已覆盖）。
- 下一步：发布第三部分第 1 步，推送前审查。

### 2026-11-11 v2.2.0 打包并替换 Shion-dev，待剩余真机验收

- **打包**：从 `74ddb24` 运行 `tools/build.py`，依赖版本一致（PyInstaller 6.22.3 / hooks-contrib 2026.9 / PySide6 6.12.0 / numpy 2.2.6），230 文件，bundle_smoke **110 项通过**，exe 版本 2.2.0，SHA-256 `9d79dc04…9014ac`。`dist/Shion-2.2.0-win64.zip` 46,380,724 字节，SHA-256 `c8fe82adf7cafedce9ac10566b49852a277f1c9ee7ae547c53de64cc44ca7a62`；2.0.0 / 2.1.0 两个 ZIP 哈希未变。
- **烟测**（隔离目录，`build/v220-release-20261111/smoke.py`）：Observer stdio 响应与 11-08 替换完全一致；聊天 MCP initialize、tools/list（三个工具）、working / need_input / done 均正常，stderr 为空，未写任何文件。
- **替换**：沿用 11-08 替换器，只改目录名。北京时间 19:36:22 完成，两次改名各一次成功，没有强制结束进程。新旧各 230 文件逐个哈希核对一致（替换后另行只读复核一次）；旧包保留为 `D:\desktop\tools\Shion-dev-before-2.2.0-20261111`。配置哈希未变，`v2_scheduler_enabled=false`、`claude_link_enabled=true`，三个 ZIP 未变。证据在 `build/v220-release-20261111/`。
- **踩坑**：①占用旧目录的是 Claude 桌面版拉起的两个聊天 MCP，只关窗口不行，要从托盘退出 Claude。②从本会话（运行在 Claude 里）后台启动的替换器会随 Claude 退出一起被结束：第一次在确认“无进程”的 3 秒内被结束，没有改名，只留下暂存副本（核对与 dist 一致后删除）。改为用户从资源管理器双击 `start_replacer.cmd` 在 Claude 外运行后成功。以后替换都按这个方式。
- 下一步：用户做剩余真机验收（英/日自然触发各一长一短、英日聊天气泡、断开后配置恢复与重新连接），通过后进入发布第三部分（推送前审查）。

### 2026-11-11 v2.2.0 发布准备第二部分：版本号、README、发布说明（本地提交，不 push）

- 版本号改为 2.2.0（exe 版本资源 2.2.0.0），`test_release` / `test_windowing` 的版本断言同步；spec V2.2 标题改为“v2.2.0 发布”。
- 三语 README 结构对齐：「功能」新增 Claude 桌面版聊天联动小节；连接步骤改为编号步骤并逐字引用个人偏好原句（与 `desktop_preference` 一致）、补断开与“清除连接记录”；补隐私（只收工具名和最多 20 字任务名，不写日志；备份含原配置全文）、常见问题、卸载、已知限制（漏调、15 分钟回空闲、须完全退出 Claude、聊天 token 不计）。ja 原先放在「機能」里的连接说明移到独立的「Claude デスクトップ版チャットとの接続」节，菜单名“AI 接続”更正为实际的“AI 連携”。按用户要求补一条已知限制：没有 Git Bash 时原 statusLine 命令经 PowerShell 冷启动可能超过 1 秒，首次刷新可能丢失原状态栏输出（v2.1.0 起已有）。
- 发布说明 `build/release-notes-2.2.0.md`（忽略目录）用户已认可：新功能 / 隐私 / 已知限制 / 从 2.1.0 升级（V2.2 未改 CC hooks，不需重连 CC；聊天连接存的是 exe 绝对路径，挪文件夹要断开再连）/ 结尾预告下一个大版本改用纸偶立绘。
- 下一步：从本提交打包、bundle_smoke、烟测，替换 Shion-dev（等用户退出诗音，不强制结束进程），然后用户做剩余真机验收。

### 2026-11-11 v2.2.0 发布准备第一部分：合并修复、查清失败、审查修复（本地提交，不 push）

- **合并**：`fix/chat-pause-display`（`c2f44ee`）本来就是本分支 HEAD，无需再合；`fix/test-exit-crash`（`8e16027`）普通合并为 `af0672e`，无冲突。`feature/v3-*` 未合入。
- **stamina 失败的原因（已复现）**：不是超时。`test_chain_preserves_exact_stdin_and_stdout` 用 `list2cmdline`（cmd 引号规则）拼命令，实际却交给 Git Bash 执行。路径带空格时会加引号，bash 保留反斜线，测试通过；worktree 路径（如 `shion-exitfix`）没有空格就不加引号，bash 把 `\` 当转义，命令找不到（返回码 127）→ 输出为空 → 断言失败。用临时 junction 复现 3/3，之后只解除链接。修复只改测试：按 `statusline_shell()` 实际用的 shell 拼命令（bash 用正斜线 + `shlex.join`，PowerShell 回退用 `& '…'`），与 spec「路径使用正斜线并按对应 shell 引用」一致；junction 路径 3/3、PowerShell 回退各验证通过。产品行为不变。
- **reviewer 审查 `master..HEAD`**：无严重问题（BOM/CRLF/非 ASCII 等配置 insert→remove 均逐字节还原）。用户选择修 1、3、5：
  - ①断开失败（配置已删除/损坏/shion 条目被改）时回执永远删不掉、菜单卡在“断开”：新增 `ChatConnection.forget()`，失败时询问“清除连接记录”，确认后只删回执、不改配置，提示用户自己检查 shion 条目（三语 `desktop_forget` / `desktop_forgotten`）。
  - ③CC 长时间思考超过 5 分钟没有 hook 事件时，遗留暂停清理会把用户的暂停悄悄解除：`_has_active_cc()` 记录最近一次 CC 活动时间，遗留暂停要在超过 30 分钟（`STALE_PAUSE_GRACE`）无 CC 活动后才清；从未见过 CC 活动仍立即清。
  - ⑤连接/断开失败只弹同一句、没有日志：改为 `log.warning` 只记异常类型（测试确认不记配置内容）；`insert` 里的 `assert` 改为 `raise ValueError`。
  - 第 2 条（轮次结束后“继续”也置灰）是 11-06/11-08 用户已认可的规则，不改。第 4 条（连接前检测 Claude 进程）及建议 6～13 留到以后：回执含整份配置的 base64 且无形状校验；非精确还原留下空 `mcpServers`；MCP 单行超 8192 字节直接退出；未知方法应回 -32601；通知锁非阻塞会丢 working/done；`read_link` 缺 KeyError；暂停时 ChatGPT 工作也会显示 working；重复 working 每次都出气泡。
- **测试**：合并后第 1 次全量 3 failed（`test_stop_work` 三项，均为 V2.2 未改动的老测试：0.3 秒定时器 `hub.end()` 与请求/子进程到达检查点的竞态；当时另有计时脚本和 reviewer 同时运行，单独跑该文件 2 次 30/30 通过）；无负载复跑全量 2301 passed、8 skipped，退出码 0。修复后全量 **2308 passed、8 skipped、2 条既有 Pillow 弃用警告，退出码 0，无退出期崩溃**，日志 `build/v220-full-{1,2,3}.log`。
- spec V2.2 章节同步了 30 分钟宽限和“清除连接记录”规则。
- 下一步：发布准备第二部分（版本号 2.2.0、README 三语核对补齐、发布说明草稿给用户看）。

### 2026-11-12 S8 第 2 项：working 抱电脑，已验收（2026-11-16，本地提交，不 push）

- **素材**：`working-hold.png`（1122×1402）。不先补白边，直接用 `align_head`（新增 `rows` 参数）按身体、脸、腿的未改动部分拟合仿射，一次重采样补边加缩放（缩放约 0.956，头部残差 12、腿 13）；只用头部拟合时腿的残差 23，所以改用全身拟合。
- **切块**（`tools/v3_hold.py`）：新图与“去掉双臂的 neutral”的差异，取粗块为芯再长回 4 像素，去掉和电脑相连的领口、缎带、裙边碎片（它们是新画与现有身体 1～3 像素错位造成的，用 5 个排除矩形和 1 个斜边多边形挡掉，坐标按 `build/v3/integrate/s8/hold/aligned-vs-current.png` 量）。输出 `slices/arms_hold.png` 和 `rig.json` 的 `arms_hold`（层级同 `arm_l`，父级 body，无 pivot）。只有一个连通块，没有单独的道具零件图。
- **接入**：`Settings.arms='hold'`；`Rig.active/rest(arms=)` 二选一（默认部件表不含 `arms_hold`，头部合成、镜像等路径不受影响）；`rest_cache` 键、`_body_frame`、`hit_test`、静态捏脸路径、`draw_key` 都带 arms；`shion/v3_display.py` 的 `STATE_ARMS={"working":"hold"}`，窗口每帧按状态设置。`Renderer.render` 在 hold 时把 `pose.arm_degrees` 置零。
- **互动**（按用户要求）：捏脸挣扎、挠痒躲闪、拎起抬手的手臂动作都不做，电脑始终抱着；身体、头、脸颊照常。`arms_hold` 区域（含电脑）命中算 body：可戳、不挠痒；肚子挠痒只对电脑外露出的肚子（抽样：默认 827 点可挠 → hold 下被块盖住的 757 点变 body，89 点仍是 belly）。
- **测试**：新增 `tests/test_v3_hold.py` 9 项；`test_v3_slice` 的允许来源加 `hold_slice`。全仓（junction，`-X faulthandler`，日志 `build/v3/integrate/s8/full/full.log`）：2790 passed、1 failed、9 skipped，正常退出；唯一失败就是上面的来源白名单（已改）。基线对比：S7 末 2772 passed + 1 偶发。
- **已知瑕疵**：①hold 时身体切片在裙边右侧有一小段斜细线、左袖口外侧有几个虚点（原来被旧手臂盖住的切片残边，没有改默认素材）；②层级默认放手臂层：缎带盖在电脑右上角之上、头发盖住电脑上缘，画稿里是电脑在缎带前面，需要用户在真实窗口确认；③working 头下沉 10px，下巴离电脑上缘很近，未发现压住。
- **验收结论**：用户 2026-11-16 确认真实窗口验收通过（抱电脑外观、层级、互动、切换状态），上面的已知瑕疵用户接受，暂不修。第 1 项的已知瑕疵（左腮红上缘毛边、dizzy 右侧细竖线、拉伸时鼓包上缘锯齿虚线、右眼右下角被盖一点）同属接受范围；其中右侧脸型衔接已在 S9 `2f6d84d` 修过。

### 2026-11-12 S8 第 1 项：右鼓版底板接入，验收一通过（本地提交，不 push）

- **合并**：master（v2.2.0，`8ed6de8`）普通合并进 `feature/v3-integrate`（`3ba5944`），无冲突；本步只合并和接入素材，不做旧版外观清理。
- **素材**：`assets/sprites/raw/v3/s6/head-right-plate.png`（1086×1448）。与 `full-left-ref.png` 的差异热图（`build/v3/integrate/s8/right-plate-diff.png`）：改动只在两侧脸颊，框外无成片改动。对位仿射接近单位阵。
- **做法**（`tools/v3_right_plate.py`）：不整张重切，两块改动区整块以新画为准，区外和左侧逐像素相同。皮肤和描边进 `head_skin`、干净底板、4 张睁眼底板；露出的鬓发进 `side_hair_l`，与皮肤不重叠（测试验证）。捏脸素材直接从新画底板切；运动公式沿用左侧，按 `mirror_sum`=1058 反射并下移 `dy`=34（新鼓包更高）。新文件在 `assets/sprites/v3/right/`，登记在 `rig.json right_side`，左侧文件不动。`v3proto/mirror.py` 有 `right_side` 就加载，没有退回镜像。
- **换边**：`auto_side` 默认打开，`SHION_V3_AUTO_SIDE=0` 固定左鼓。`tools/v3_mirror_check.py` 加“头发甩到 ±4°”两列。
- **踩坑**：①新画里是睁着的 smug 眼，共用的干净底板里残留橙色虹膜，右侧 happy/sleep/dizzy/yawn 眼睛下方透出来。原因是去眼睛的条件限制在皮肤洪泛区内，眼睛碰到刘海就不算封闭的洞。已修，并加测试（11 个表情、睁眼/半眨/闭眼三档，眼窗内右侧不得有左侧没有的橙色，眼睛部件和刘海遮罩与左侧一致）。②曾按“眼窗内一律取左侧像素”试过：新鼓包比镜像位置高，上缘伸进眼窗，被裁平，所以改成“窗内不取睁眼颜色，皮肤和腮红照新画”。③脸部合成在右侧要用右侧底板的 box，不能沿用左侧 box（`v3proto/face.py`）。④“遮罩落在基底皮肤上”这类启发式要先用左侧量一下基线（左侧自己只有 81%）。
- **测试**：V3 子集 475 passed、1 skipped（日志 `build/v3/integrate/s8/v3-3.log`）；合并后的全仓等第 2 项完成后一起跑。
- **已知瑕疵（用户决定暂不修，第 2 项后真实窗口验收时在 320 高、右鼓状态捏脸检查，肉眼可见再修）**：左腮红上缘毛边；dizzy 右侧静止时一条极细竖线；捏脸拉伸时鼓包上缘的锯齿虚线；右眼右下角被盖住一点。
- 下一步：S8 第 2 项，working 抱电脑（`working-hold.png`）；`raw/v3/s6/` 里的 `collapse-pose.png`、`bed-scene.png`、`desk-scene.png` 属于 S9，不处理。

### 2026-11-11 全仓测试汇总后进程崩溃：已定位并修复（分支 fix/test-exit-crash）

- **现象**：全仓 pytest 打印汇总后，进程偶发以 0xC0000409、`Fatal Python error: Aborted`（退出码 3）或 access violation（139）退出。三者是同一个退出期原生崩溃，只是有没有开 faulthandler 的区别。V2.2 起点 `45d87b3` 上就有，和 V3 无关；修复前全仓 3 次崩 2 次。
- **原因**：测试把**显示过的顶层 Qt 窗口**留到了解释器退出，PySide6 退出时的析构顺序不定，偶发崩溃。窗口留下来是因为按钮信号连着捕获 `self` 的 lambda，引用挂在 C++ 连接上，gc 回收不了，只 `close()` 不会释放它。主犯是 `test_permission.py::test_panel_title_is_plain_text`（只跑它 24 次崩 3 次；整个文件去掉它 16 次 0 次）。另外 `PetController.dispose()` 漏清检查点面板 `_checkpoint`，`test_per_session_remote` 3 项、`test_session_labels` 1 项各留下一整套控制器和窗口；`test_weekly` 的 `deleteLater()` 没处理延迟删除。
- **修复**：上述测试改为真正销毁窗口（`deleteLater()` + `sendPostedEvents(DeferredDelete)`）；`dispose()` 也清 `_checkpoint`；`tests/conftest.py` 加会话级兜底（结束时停掉定时器、销毁剩余顶层窗口）。
- **验证**：单个主犯测试并行 24 次、相关 5 个文件组合并行 12 次，全部正常退出（修复前分别崩 3 次、4 次）。全仓并行 3 次：都是 16 failed、2285 passed、8 skipped，退出码 1，无崩溃输出。16 项与修复前基线相同：`test_chat_remote_boundary` 15 项，加 `test_stamina::test_chain_preserves_exact_stdin_and_stdout`（在这个 worktree 里单独跑也稳定失败，修复前基线也一样，与本次无关，未查）。
- **踩坑**：①测试里显示过的窗口必须销毁，不能只 `close()`；②Windows 上没有控制台时 Qt 消息不写 stderr，排查时要设 `QT_FORCE_STDERR_LOGGING=1`（这次确认了不是 qFatal）；③崩溃是概率性的，单次全仓不崩不能说明没问题，要并行多跑几次。
- **待做**：真实程序退出时（`app.exec()` 返回后）也有显示过的面板活到解释器退出，可能同样在退出时静默崩溃，没查。

### 2026-11-11 S7 第 6 条“先显示上一帧”的回归修复（用户批准）

- **问题**：后台排着上百个预热任务时（例如启动头几秒），这一帧要的素材（如某表情的捏脸素材）排在队尾，后台每做完一项马上又拿锁，主线程每帧都判断“会等锁”而一直显示旧图：子集测试里连续推迟 102 帧（约 3 秒）。改第 6 条之前最坏只卡一个后台任务 + 一次现算（约 0.1 秒）。
- **修法**（`shion/v3_window.py`）：
  1. `MAX_DEFERRED = 3`：连续推迟 3 帧（约 50ms）后不再推迟，主线程直接等锁现算；画出新帧后计数清零。
  2. 推迟的那一帧不再直接 `return`：V2 变换照常更新，后面的遮罩重建和 `update()` 照常走（遮罩按“旧图 + 新变换”画，和屏幕一致）。原来直接返回会让旧图按新变换画、伸出遮罩（`test_lift_shake_and_landing_never_clip_visible_pixels[320]` 抓到 1 个像素）。
  - 中间试过“推迟时 `_frame` 也留在上一帧”，不行：父类 V2 窗口拖动时自己也写 `_frame`，会把 V2 倾斜带回来，状态姿态测试读到的姿态也会跳。已放弃。
- **测试**：`tests/test_v3_prewarm_thread.py` 新增“后台一直占锁时最多推迟 MAX_DEFERRED 帧、第 4 帧等锁画出”；`test_mouse_moves_never_render_a_frame_each_the_timer_does` 改为按真实 16ms 间隔推进、最多等 3 秒，失败时打印统计。
- **回归**（junction，`-X faulthandler`，日志 `build/v3/integrate/defer3/`）：display+gestures 子集 96 passed；V3 473 passed、1 skipped；全仓 2772 passed、1 failed（`test_stamina` 满载偶发）、9 skipped。**正常退出，无崩溃**。
- **首次捏脸**（改前 `498d456` 导出 vs 改后，交替 6 轮，捏脸 20 帧里最长一帧的均值，`defer3/first-pinch.txt`）：启动后首次 23.1 / 24.1ms，切表情 0.3 秒后 29.1 / 28.8ms，切表情 4 秒后 28.9 / 24.6ms，另一组首次 26.6 / 25.2ms，均在波动内。
- `test_v3_side::test_switch_frame_does_not_compose_on_the_main_thread` 在前一轮全仓里以 41.2ms 超过 40ms 线失败过一次（换边默认关闭，满载波动），本轮通过。

### 2026-11-11 合入 fix/test-exit-crash（合并提交 0abf44a）

- 冲突 2 处（`tests/conftest.py` 两个会话级收尾 fixture、本页两段新记录），按用户决定两边都保留；`shion/controller.py` 自动合并。
- **测试**（junction，`-X faulthandler`，日志 `build/v3/integrate/merge/`）：V3 `-k v3` 471 passed、1 failed、1 skipped；全仓 2755 passed、17 failed、9 skipped，26 分钟。**两次都正常退出（退出码 1 = 有失败），没有崩溃输出。**
- 17 项失败：`test_chat_remote_boundary` 15（见下条）、`test_stamina` 1（满载偶发，同前）、**新增 `test_v3_gestures.py::test_mouse_moves_never_render_a_frame_each_the_timer_does`**。
- **新增那项不是合并引入**：`35751a3`（S7 审查修复）导出上单独跑也失败，`b1ff143` 上通过。原因是第 6 条“后台占锁时先显示上一帧”：测试在同一瞬间连推 10 帧、不给后台留真实时间，10 帧全被推迟（`deferred=10`）。按真实 16ms 间隔推进时只推迟 1 帧就画出来了，界面行为符合第 6 条的设计。修复见下条。

### 2026-11-11 `test_chat_remote_boundary` 15 项失败：查明并修复

- **结论：不是环境、时间或测试互相污染，是 `45d87b3` 提交漏了要测的代码。** 11-08 那次 `2344 passed、10 skipped`（`build/v22-acceptance-full-20261108.log`，17:28，比提交早 1 分钟）跑的是**当时的工作区**（progress 原文“全量测试当前工作区”，控制器是分片暂存的），不是提交本身：那次共 2354 项，`45d87b3` 干净导出只收集到 2309 项。
- **证据**：
  1. 干净导出单独跑该文件：15 failed、13 passed，每次一样（不随时间、不靠别的测试）。
  2. 失败全是同一处：只暂停 CC、Claude 聊天仍在工作时，`sprite_name` 是 `stop`，测试期望 `working`。spec“聊天与 CC 同时工作时，只暂停 CC……本体仍显示工作中”与测试一致。
  3. `45d87b3` 没有改 `shion/state.py`；其中 `State.current()` 把 `paused → "stop"` 排在 `observed_working → "working"` 前面。
  4. 只在导出副本里把 `observed_working` 提到 `paused` 前面：该文件 + stop_work / continue_after_stop / chatgpt_ui / controller / per_session_remote / state 共 310 passed。
- **最小复现**：在 `45d87b3` 导出目录运行 `python -m pytest -q tests/test_chat_remote_boundary.py::test_chat_started_after_cc_pause_never_inherits_pause_display`（CC prompt → `stop_work()` → 聊天开始 → 仍显示 stop）。
- **顺带发现**：主目录 `feature/v2.2-chat-mcp` 本次会话开始时有 8 个未提交改动（含 `shion/state.py`、`controller.py`）和未跟踪的 `tests/test_head_touch.py`，11-11 调查中途被清空，没有 stash/reflog 记录（不是本会话操作）。是否就是 11-08 漏提交的那部分，无法再核对。
- **修复**（用户批准）：分支 `fix/chat-pause-display`（从 `45d87b3`，提交 `c2f44ee`），`State.current()` 改为 聊天工作中 → 暂停 → CC 工作中；相关 9 个文件 391 passed。已合入本分支（`498d456`）。

### V3 第 2 步：接入诗音本体（S1～S7 完成，已验收）

- 分支 `feature/v3-integrate`，worktree `D:\desktop\work\shion-v3integrate`。起点 `feature/v2.2-chat-mcp` 的 `45d87b3`，已合入 `feature/v3-rig`（检查点 `3ec5578`）。本地提交，不 push。
- 修订方案 2026-11-09 已批准（计划原稿 `docs/v3-integration-plan.md` 在被合入的 V3 分支里，批准版以会话方案为准），批准时的 5 点调整：
  1. 只能从鼓脸颊拎起诗音（拎起 = 真实移动窗口，松手沿用现有下落/落地）；首次以 V3 启动时气泡提示一次「捏着脸往上提可以挪我」（`v3_lift_hint`，三语，存档记已提示）。
  2. 换边只镜像脸部皮肤（含鼓脸颊），以脸部中线为轴，按 `rig.json mirror.swap_layers` 对调左右鬓发顺序；头发、刘海、花饰、发带、五官、身体不镜像。先做左右各一张验证快照（8 表情、捏脸拉伸中、拎起中），不行再讨论新画右鼓版底板。
  3. 换边在一次眨眼的闭眼帧完成，鼓脸颊用捏脸松手回弹弹簧“啵”一下并给头发冲量，不做水平压扁；死区、只在停稳时判断、拖动中不翻。
  4. 新台词键（三语）：`cheek_pull_combo`、`cheek_lift`；`head_knock` 系列现有文案确认前不启用。
  5. 需新画清单优先级：working 道具 > collapse/slump > desk/bed > stop > yawn > neglect1（S6 改为：working 道具 > 右鼓版脸部底板 > collapse/slump > desk/bed > stop > yawn > neglect1）。验收线：互动场景 DPR1.5 平均 ≥55 FPS、paint P95 ≤14ms；待机/工作 CPU ≤ 单核 3% 且不超过 V2 的 2 倍。**（此条已在 S2 改为新验收线，见下方 S2 记录。）**
- **当前进度**：S1～S6 已验收（S5 换边已实现但**默认关闭**）；S7 全仓回归、CPU/内存评估、reviewer 审查、文档收尾已完成（2026-11-10），审查中级问题 1～6 已按用户要求修复（2026-11-10）；**S7 真实窗口验收通过（2026-11-11），V3 第 2 步收工**。仍在 `feature/v3-integrate`，未合并 master、未 push。
- **下一步候选**：
  1. 审查低级问题 7～12、14（未修，用户决定暂不修，可按需挑）；第 13 条 `cheek_pull_combo` 对 V2 也生效，用户确认保留并已写入 spec。全仓汇总后的退出崩溃是 V2.2 起点就有的问题，已在 `fix/test-exit-crash` 修复并合入本分支（见上方 2026-11-11 记录）。
  2. **S8：接入新画素材**：右鼓底板已接入并打开换边（见上方 2026-11-12）；抱电脑已验收并提交（`9af0aaf`）；S9 姿势变体完成（见最上方 2026-11-16）。
  3. 可选 CPU 优化：待机时遮罩重建约 7.6 次/秒、占主线程 CPU 约三分之一，可按姿态漂移判断少建。
  4. 合并到 master 的准备（另起计划）；`head_knock` 文案已启用，无待确认项。

#### 2026-11-10：S7 审查修复（中级 1～6）

- **做了什么**：
  1. 大 dt：`_refresh` 每帧最多推进 `MAX_DT=0.25` 秒（`shion/v3_window.py`），隐藏 10 分钟后第一帧 <0.2 秒、动画只前进 0.25 秒。
  2. 淘汰后重新预热（`shion/v3_prewarm.py`）：头部帧按“在缓存或在排队”判重，不再用“曾经请求过”；`request_blinks` 每帧只补当前表情缺的档；失败的记 `failed` 不重试；`collect` 淘汰时先不动当前表情的帧（`FRAME_LIMIT=64`）。去掉 `blink_requested`。
  3. 仿射 QImage 缓存 64→8（`shion/v3_layers.py` `QFRAME_LIMIT`），仍是副本，不共享 numpy 内存。
  4. 后台线程退出：`_BackgroundExecutor.shutdown()`（取消排队、哨兵、join 1 秒）、`Prewarmer.shutdown_pool()`，挂 `atexit` 和 `aboutToQuit`；`tests/conftest.py` 会话结束时调用。测试仍用真线程（S3/S4 卡顿回归要测真线程）。
  5. 右键/中键按下或松开不再清 `_v3_gesture`，拎起中右键后左键松开照常 `release_lift()`。
  6. 主线程不等后台锁：已缓存的反应脸补丁不抢锁直接取；新 `Prewarmer.would_block()`——要现算的东西没缓存且锁被后台占着时，本帧保留上一帧画面、下一 tick 再画（`v3_stats["deferred"]`）。
- **测试**：新增 `tests/test_v3_prewarm_thread.py` 10 项（大 dt、拎起/捏脸中右键、淘汰后重预热与保留当前表情、失败不重试、QImage 缓存上限、线程关闭与重建、等锁时推迟一帧、已缓存补丁不抢锁）。`test_v3_display::test_mask_rate_limited_and_follows_state` 改为看“状态切换后第一张真正画出来的帧”更新遮罩（后台占锁时那一帧会被推迟，这是第 6 条的预期效果）；`test_v3_gestures` 去掉对已删除的 `blink_requested` 的断言。V3 全部 472 passed、1 skipped。
- **全仓回归**（junction，`-X faulthandler`，`build/v3/integrate/s7/fix/all-tests.log`）：2756 passed、16 failed、9 skipped，16 项与 S7 第一次完全相同（chat_remote_boundary 15 + stamina 1，都与 V3 无关）。**汇总后进程以 abort 退出（退出码 3，faulthandler：`Fatal Python error: Aborted`，当时只剩一个线程、没有 Python 栈）**——预热线程已被关掉，不是它引起。**在未改动的 V2.2 起点 `45d87b3` 干净导出上跑全仓也一样 abort（退出码 3）**，所以这个退出崩溃（以及早先的 0xC0000409）是 V3 之前就有的问题，大概率是解释器收尾时 Qt 对象析构顺序，未进一步定位。
- **对比**（`b1ff143` 导出 vs 修复后，6 轮，18:38～18:55，`fix/first-pinch*.txt`、`fix/cpu.jsonl`）：
  - CPU（320@1.5，`--warmup 20`，2 轮）：待机 30.3/24.6 → 27.6/29.7，工作 26.9/24.0 → 20.4/23.9，没变高。
  - 首次捏脸首帧均值 18.0→20.4ms（另一组 18.8→17.5ms）；切表情 0.3 秒后 25.9→30.0ms；切表情 4 秒后 11.9→15.3ms。cProfile 两版这一帧做的事相同，新加的判断不占时间；20ms 上下的帧是遮罩重建（`setMask` 7～8ms）恰好落在那一帧，两版都有，属于时序波动。切表情 0.3 秒后的帧仍常到 35～40ms，原因是那一帧本身要现算新表情的东西、而后台占锁时会推迟一帧再算，最终还是要算一次；第 6 条只保证“等锁时界面不卡住”，没有减少这次计算。
- **待用户验收**（隔离启动 V3，`SHION_DATA_DIR=build3\integrate\s7\data`、`SHION_PORT=47699`）：① 拎着脸颊时按一下右键（会弹菜单），再松左键能正常放下；② 隐藏诗音几分钟（或电脑睡眠）后恢复不卡；③ 切表情后马上捏脸/摸头不卡；④ 眨眼正常、待机/工作看着同之前。

#### 2026-11-10：S7 全仓回归、CPU/内存评估、reviewer 审查、文档收尾

- **全仓回归**（建 `.venv`、`assets/sprites/raw` junction，`-X faulthandler`，22 分钟）：**2742 passed、16 failed、9 skipped，退出码 1（正常的“有失败”），这次没有出现 0xC0000409**。旧 16 项基线失败（process_sheets 10、install_hooks 2、connection_ui 2、hook 1、pause_badge 1）**全部通过**——都是缺 junction 导致。剩下 16 项：`test_chat_remote_boundary` 15 项在未改动的 V2.2 起点 `45d87b3` 和 S6 `5a79587` 的干净导出上同样失败，**不是 V3 引入**（主目录 `feature/v2.2-chat-mcp` 有未提交改动，可能就是在修这些，本次没碰）；`test_stamina::test_chain_preserves_exact_stdin_and_stdout` 单独重跑在三处都通过，属满载下偶发。比对表 `build/v3/integrate/s7/baseline-comparison.json`，日志 `all-tests.log`。0xC0000409 只复现于早先 V3 原型分支的两次全量跑，本次未复现；reviewer 指出的“后台预热守护线程退出时仍在 PIL/numpy 里工作、多数 V3 测试用真线程”是最可能的原因（待确认，见审查第 4 条）。
- **CPU 排查**（真实窗口 320@1.5，6 个提交各自 `git archive` 导出、统一用 S6 版 `v3_perf`，同一时段乱序轮流跑；预热等待 3 秒 2 轮 + 20 秒 3 轮，各 30 秒；15:17～16:03；`build/v3/integrate/s7/cpu/summary.md`）。单核%平均：

  | 版本 | 待机（等 3 秒） | 待机（等 20 秒） | 工作（等 3 秒） | 工作（等 20 秒） |
  |---|---|---|---|---|
  | V2 基线 45d87b3 | 23.7 | 23.9 | 6.4 | 5.8 |
  | S2 a7133f2 | 24.9 | 27.0 | 24.4 | 25.1 |
  | S3 3387b28 | 32.4 | 27.9 | 26.4 | 23.8 |
  | S4 b700221 | 32.6 | 29.3 | 29.1 | 24.7 |
  | S5 d77197a | 33.4 | 26.8 | 28.4 | 24.5 |
  | S6 5a79587 | 36.1 | 28.5 | 34.0 | 22.5 |

  **结论：没有哪一步带来常驻 CPU 退化**。等预热做完后 S2～S6 待机 27～29%、工作 22～25%，在波动内。“回升”有两个原因：① S6 记录只等 3 秒就开始测 30 秒，S3 起后台启动预热（捏脸素材、反应脸补丁）、S6 又多 3 个表情，都落在测量窗口里（等 3 秒时 S3～S6 比 S2 高 7～11 个点）；S2 当时测 60 秒，被稀释。② 机器今天更慢：同一份 S2 代码每帧计算中位数今天 8.8ms，S2 记录是 5.55ms（今天 CPU 约 2.0GHz/最高 2.4GHz）。按今天同时段数据，S6 待机 28.5% ≤ V2 待机 2 倍（47.8%），工作 22.5% ≤ V2 待机 23.9%，总 CPU <1%，**都在验收线内**（工作是临界）。`tools/v3_perf.py` 加 `--warmup`（默认 3，排除预热用 20）。
- **待机帧耗时去向**（S6 代码 30 秒 cProfile，`cpu/profile-idle.txt`）：主线程 6.9 秒中 `setMask` 1.65 秒、遮罩更新合计 2.25 秒（约 7.6 次/秒、每次约 7ms），`drawImage` 1.38 秒。遮罩是可选优化点（列为下一步候选，未改已验收的遮罩逻辑）。
- **内存**（`tools/v3_mem.py` 分项；真实应用测法同 S5，`build/v3/integrate/s7/ws/ws2.ps1`，每次启动 25 秒后取 5 次中位数，同时记任务管理器的“专用工作集”）：
  - 分项（真实窗口 260@1.5，只开窗口）：能统计到的图片/数组 86.8MB，大头是 rig 源图（整画布稀疏遮罩：各表情捏脸保护遮罩 18MB、pink_cleanup 6MB、face_contour 6MB、刘海遮罩 3MB）和头发位移场缓存 11.5MB；头部帧本身很小（每张约 0.2MB，帧缓存约 6MB）。另有 scipy 导入约 42MB（DLL）。离屏测时会多一个 DPR1 的渲染器，真实窗口只有一个。
  - 削减（都不改画面）：窗口用 rig 的稀疏遮罩改存有内容的一块（`shion/v3_memory.py` `SparseCanvas`，crop 逐像素相同），有 face_plate 时释放用不到的 face_contour；捏脸只留平面纹理（原来同一份存了两种排列）；反应脸遮罩缓存 64→8（只是建补丁的中间结果）；头发位移场存 float32；pink_cleanup 按 alpha 取范围（只用于整张叠加，再省约 1.5MB，下面的真实应用数字未含这一项）。原型唯一改动：`Rig.rest` 叠 pink_cleanup 时带偏移（普通图偏移为 0，行为不变）。
  - 结果：只开窗口工作集 205.8→**170.8MB**，统计到的图片/数组 86.8→52.7MB。**真实应用**（同时段 4 轮）：总工作集 V3 改前平均 242MB → **改后平均 223MB**（199/197/247/251，启动间呈两档，噪声 ±25MB，V2 自己也在 145～174 之间跳）；专用工作集 169→**144MB**（稳定，−25MB）；V2 同时段 162MB / 84MB。按平均值达到 ≤230MB 目标，停止削减。
  - 诊断：V3 窗口待机时真正在用的页只有约 40MB（清空工作集后 44 秒只长回 41MB），工作集大部分是驻留但闲置的 DLL 和源图页，所以启动间波动大。没有用“启动后主动清空工作集”的做法（只是让数字变小，提交内存不变）。
  - 流畅度：V3 全部测试 462 passed（含 S3/S4 卡顿回归）；首次捏脸帧（启动 15 秒后，8 轮）中位数改前 21.7ms / 改后 18.5ms；切表情 4 秒后捏脸首帧 10.8 / 11.9ms（均值 11.3 / 11.6，波动内）；切表情 0.3 秒后捏脸首帧两边都常到 35～55ms（主线程等后台眨眼帧的锁，改前就有，18 轮均值 30.2 / 33.3ms，波动内），记录在 `mem/first-pinch*.txt`。
- **reviewer 审查**（相对 45d87b3，报告原文 `build/v3/integrate/s7/review.md`）：**严重 0**；中 6、低 8。我核实了中级第 1、5 条确实存在：
  1. `_refresh` 的 `dt` 没上限，`advance` 按 1/120 秒切子步：窗口隐藏几分钟或电脑睡眠恢复后第一帧可能卡几秒。
  2. 帧缓存满 64 被淘汰的帧不会再预热（`requested` 没清），切回该表情时眨眼由主线程现算。
  3. `_v3_qframes` 每条是头部帧的 QImage 副本，内存翻倍。
  4. 后台预热守护线程退出时仍可能在跑，多数 V3 测试用真线程（可能与 0xC0000409 有关）。
  5. 拎着脸颊时按一下右键会清掉手势，左键松开不走 `release_lift()`，拎起状态卡住。
  6. 低优先级后台线程持锁，主线程首次切表情等锁卡顿。
  低级：prepare 中途异常留半成品、rig 级懒缓存双渲染器并发、换边失败每帧重试、悬停每次移动都做完整命中、失焦未复位 V2 按下状态、两次隐藏覆盖恢复标记、`cheek_pull_combo` 对 V2 也生效（用户确认保留）、若干漏测。中级 1～6 已修（见下条），低级未修。
- **文档**：`docs/spec.md` 新增“V3 正式接入”章节；`docs/v3-integration-plan.md` 分步表标注各步状态；V3 第 0/1 步的长记录原样搬到 `docs/progress-archive/2026-11.md`。
- **junction**：任务结束前已单独解除 `.venv`、`assets/sprites/raw` 两个链接（只删链接），目标目录仍在。
- **待用户验收**：① 隔离启动 V3（`SHION_DATA_DIR=build3\integrate\s7\data`、`SHION_PORT=47699`）切表情后立即捏脸/摸头不卡、眨眼正常、待机/工作看着和之前一样；② 看审查报告，决定中/低级问题修哪些。

#### 2026-11-10：S6 状态姿态与需新画清单，用户真实窗口验收通过

- **做了什么**：
  - 状态姿态表 `STATE_POSES` 与周期动作 `StateMotion`（`shion/v3_display.py`），只用原型 Pose 已有字段（头部位移/旋转、身体下压、手臂角度）。working 头略低 + 每 4～6 秒轻点头（0.5 秒）；neglect1/neglect2 低头；slump 下压低头手臂收拢；collapse 最大下压低头（站姿）；desk 低头；sleep/bed/neglect1/slump/collapse 呼吸和眨眼放慢；yawn 每 6～8 秒一次上抻（约 2.5 秒）；dizzy 头部画圈（半秒渐入）；喂零食时点头咀嚼。stop 双臂略外抬作占位。幅度是初值。
  - 窗口接入（`V3PetWindow._v3_state_pose`）：静态姿态 0.35 秒缓动到位；换状态时上一状态的周期动作余量衰减掉，不跳；捏脸/摸头/敲头/挠痒/拎起期间整体淡出、结束淡回；周期动作进行中临时 30 FPS，其余帧率不变；全部走仿射路径。V2 动画器的整图点头在 V3 下关掉（`Animator.whole_nod`，V2 默认不变），避免叠两次。
  - 原型唯一改动：`Settings.breath_rate`、`Settings.blink_gap`（默认 1，呼吸/眨眼时间线逐位不变；呼吸相位用单独累加的 `breath_time`，改速率不跳相）。
  - 碎屑锚点：`PetWindow.mouth_anchor()`（V2 位置不变）与 `start_chewing()`（V2 什么也不做）；V3 覆盖为 rig 嘴部中心，跟随低头/点头和 V2 压扁/倾斜/跳。控制器和 `--panel eating` 截图都改用它。
  - 参考图工具 `tools/v3_art_refs.py`（`refs` 生成 GPT 输入参考图和 refs.json，`pad` 把 GPT 输出等比缩放白边补齐）；`tools/v3_perf.py` 加 `state:<名字>` 场景。
  - **需新画清单**写进 `docs/v3-integration-plan.md`“需新画清单”章节，按用户定序：working 道具 > 右鼓版脸部底板 > collapse/slump > desk/bed > stop > yawn > neglect1；每项写明 GPT 输入参考图（含尺寸）、背景、分层、切片/对位工具、接入改动位置。
- **试拼三表情**（S0 留下的部件按现五官比例缩放，`build/v3/integrate/s6/trial-faces.png`）。用户决定：**slump、neglect1 采用**；yawn 嘴 ×1.0 不采用，另出以嘴中心放大 1.6 / 1.8 倍的对比（`build/v3/integrate/s6/trial-yawn.png`），**用户选 1.8 倍**。
- **新表情接入**：新工具 `tools/v3_s0_faces.py` 生成 `tired`（neutral 底 + 半闭眼）和 `bored`（neutral 底 + 半闭眼 + 波浪嘴）的五官图，以及 `yawn`（sleep 底 + 张大嘴放大 1.8 倍，`YAWN_SCALE`）（`assets/sprites/v3/expressions/expr_tired_*`、`expr_bored_*`、`expr_yawn_*`）并写 rig.json（部件、`faces`、表情槽位，眨眼轴取新眼底边上 1 像素）；`tools/v3_face_features.py REGIONS` tired/bored 沿用 neutral 范围、yawn 沿用 sleep；再跑 `tools/v3_cheek.py` 重建捏脸素材（原 8 个表情的素材重建后逐字节不变）。`STATE_EXPRESSIONS` 改为 slump→tired、neglect1→bored、yawn→yawn，预热自动包含。生成命令：`python -m tools.v3_s0_faces` 然后 `python -m tools.v3_cheek`。检查图 `build/v3/integrate/s6/new-faces-check.png`、`yawn-check.png`（睁眼/眨眼中/捏脸三格正常，yawn 与 sleep 行为一致）。踩坑：Rig 加载时校验捏脸素材必须覆盖全部表情，所以工具先移除 `interactions.cheek_left`，由 `v3_cheek` 整体重建。
- **状态总览**：`build/v3/integrate/s6/states-dpr1.png`、`states-dpr1.5.png`（`tools/v3_state_sheet.py`，四档高度 × 全部状态）。
- **性能**（真实窗口 320@1.5，各 30 秒，`build/v3/integrate/s6/perf*.jsonl`）：同一时段对比 S6 前（`499c6b4`）/后：待机单核 34.5%→32.2%，工作 29.3%→30.1%，**S6 没有带来退化**。slump 19.9%、collapse 18.7%（比待机低，帧率降到 9～12）；dizzy 68.2%（总 CPU 2.1%，V2 本来就整图 60 FPS 摇晃，且 dizzy 是几秒的临时状态）。今天整体比 S2 记录高（V2 待机 24.5% vs S2 22.0%，V3 待机 32% vs S2 17.8%），按 S2 的工作线（≤V2 待机单核）V3 working 超线，改动前就超；机器状态不同，**留 S7 统一复测评估**，和内存一起。
- **测试**：新增 `tests/test_v3_state_pose.py` 18 项（姿态表覆盖、工作点头间隔、哈欠/画圈/咀嚼、压身体时头跟着脖子、换状态不跳、点头走仿射且 V2 不再整图点头、呼吸眨眼放慢、互动淡出淡回、嘴部锚点位置与跟随、V2 锚点不变、原型默认时间线不变、参考图尺寸与 refs.json 一致、pad）回归（V3 全部 + pet_window/touch_actions/motion_update/idle_life/controller/state/lines/animator/effects）**850 passed、1 skipped、0 失败**，日志 `build/v3/integrate/s6/s6-regression.log`。接入 tired/bored 后重跑（加 1 条映射测试）：851 中 1 条失败——`test_v3_slice.py::test_committed_rig_v2_is_consistent` 只认三种部件来源，新增来源 `s0_part` 后补进允许列表（`source` 在代码里只用来区分垫底），该文件重跑 16 passed；日志 `s6-regression-2.log`。接入 yawn 后同组回归 **851 passed、1 skipped、0 失败**（`s6-regression-3.log`）。
- **验收工具**：`tools/v3_state_preview.py`（只开 V3 窗口 + 按钮面板，可切到菜单里没有的 neglect1/yawn/slump/collapse，带“喂零食”按钮；不连 Claude、不读写存档）。喂零食碎屑和菜单固定表情另用隔离启动的完整应用看（`SHION_INSTANCE_NAME` / `SHION_DATA_DIR=build3\integrate\s6\data` / `SHION_PORT=47699`）。
- **验收**：用户按下列清单用预览工具和隔离启动的完整应用验收，回复“没问题”。清单：① 菜单固定表情逐个切：working 低头和点头、neglect1/2 低头、slump/collapse 下压低头、yawn 偶尔上抻、dizzy 头画圈、desk 低头，切换不跳；② 工作中点头自然、不和整图点头叠加；③ 喂零食：碎屑从嘴里掉、头在点；④ 低体力状态下捏脸/摸头时姿态先收回、松手后回去；⑤ slump、neglect1、yawn 的新表情在桌面尺寸下看着对、眨眼正常。

#### 2026-11-10：S5 收尾（用户认可 S5 处理）

- 换边保持默认关闭，等新画右鼓版脸部底板后再开。
- **删除临时开关 `SHION_V3_FPS30`**：卡与降帧无关（原因见 S4 踩坑），开关已移除（`shion/v3_display.py` 的 `FPS30_ENV` 与对应测试）。
- **两条偶发超线的测试**：
  - `test_mouse_handler_cost_stays_far_below_the_frame_budget`：命中判断 P95 线 1.5ms → 3ms。单独跑 0.3～0.5ms，全量跑机器有负载时到过 1.57ms；3ms 仍不到一帧（16ms）的五分之一，真退化（每次命中重新合成，约 10ms 以上）照样会抓到。
  - `test_idle_is_mostly_affine_and_hair_settles_after_each_episode`：查下来**不是计时问题**，是窗口里的轻摆包络 `SwayEnvelope` 没设种子，30 秒里摆 2 次还是 3 次随机，占比在 60% 上下浮动。测试改为固定种子 1/2/3 各跑一次（线仍 60%）。实测三个种子各两次占比 70.7%～73.1%（眨眼等仍有少量随机，不完全一样），余量足够。
- 内存记为待优化项，S7 统一评估。

#### 2026-11-10：S5 换边逻辑完成，因右鼓素材问题默认关闭

- **做了什么**：`desired_side`（`shion/v3_display.py`）：窗口中心在可用区域右半边 → 左鼓，左半边 → 右鼓，中线两侧死区 max(5% 宽, 40px) 内保持。`V3PetWindow` 每帧检查“停稳”（位置/尺寸/DPR 连续 0.5 秒不变，且没在拖动/下落/按下/拎起/互动/跳/程序动作），停稳后需要换才在后台加载另一侧 rig 并建渲染器（`load_rig` / `_build_side`），主线程登记预热；新侧当前表情的睁眼帧、最深闭眼档、捏脸素材就绪后先眨眼，在闭眼最深处（实测眨眼开始后 0.062 秒）换 rig/渲染器/预热器，新侧脸颊从外拉 30% 弹回（“啵”）并给头发冲量，不出反应脸、不说话、窗口几何不变。准备途中被挪回原侧则取消；换走的一侧闲置 5 分钟释放（rig、渲染器、预热缓存）。启动时按恢复后的位置直接设定侧，不播过渡，用不到的一侧不留。渲染器缓存键改为 (侧, 高度, DPR)，每侧最多两份。右侧捏脸把传给动画器的点按 `Cheek.motion_x` 反射，外拉在两侧都是外拉。拎起倾斜由水平速度驱动、绕抓住的脸颊转，两侧角度相同（对照图 `build/v3/integrate/s5/lift-tilt-left-vs-right.png`），没有额外取反。
- **为什么默认关闭**：真实窗口验收发现右鼓时“脸歪了、两眼之间的刘海中间空心”。用原型直接渲染右侧（与窗口设置无关）画面相同，问题在 S5a 的镜像素材本身：可见的脸部底板画在刘海之上、带着刘海发梢，底板以两眼中线镜像后这些发梢翻到对面，和没镜像的头发对不上（`build/v3/integrate/s5/head-left-vs-right-zoom.png`）。S5a 验收看的是放大局部，桌面尺寸下的整体效果当时没暴露。用户决定暂停换边：`auto_side` 默认 False，环境变量 `SHION_V3_AUTO_SIDE=1` 可开启试用；等新画右鼓版脸部底板再打开。
- **顺带修掉的问题**：S4 的“已完成的表情不抢锁”用 `cheek.backgrounds` 判断，但后台 `prepare` 做到一半时它已经有了（`protection` 还没写），主线程跳过锁就会 KeyError。改为 `_locked()` 里记录“整段做完”的集合（`surface._v3_cheek_done`），快速路径和换边就绪都看它。
- **数据**（离屏单窗口，260 高、DPR1.5）：单侧常驻比空进程多约 135MB（工作集 170MB）；换边准备（挪过去到换完，含 0.5 秒停稳）2.0 秒，新侧其余预热再约 6.5 秒；双侧同时存在工作集 269MB、峰值 298MB；释放旧侧后 195MB（未完全回落，可能是 Python/Qt 没立即把内存还给系统，未验证）。换边那一帧 17～26ms（一次全量测试跑中超过 40ms，未定位）。真实应用总工作集（260 高，启动后 25 秒，两次）：V2 约 184MB，V3 约 286MB。
- **测试**：新增 `tests/test_v3_side.py` 21 项（死区/多屏、启动直接设定、停稳后眨眼换并“啵”、按下中不换、死区不准备、挪回取消、5 分钟释放、右侧捏脸外拉与拎起、换边帧耗时、默认关闭与环境变量开启）。`tests/test_v3_display.py` 的 `make()` 固定 `auto_side=False`。两条计时类测试在长时间全量跑里偶尔略超线、单独跑通过：`test_mouse_handler_cost_stays_far_below_the_frame_budget`（P95 1.57 vs 1.5ms）、`test_idle_is_mostly_affine_and_hair_settles_after_each_episode`（59.4% vs 60%，依赖随机轻摆间隔），当时未放宽；已在 S5 收尾处理（见上方）。


#### 2026-11-10：S4 拎脸颊移动真实窗口，移除 S3 过渡拖动，用户真实窗口验收通过

- **做了什么**：只能从脸颊拎起：脸颊上相对按下点向上 >12 逻辑像素且竖向 >1.2×横向，就 `begin_lift(cheek=True)` 并复用 `PetWindow` 的整套拖动（`drag_started`、移动窗口、`drag_finished`、慢放原地停留并夹边、速度 ≥450px/s 或放到任务栏下落、落地 `squash("land")`），不回原站位。拎起中 V3 的 `root_offset` 每帧置 0（窗口自己在动），`root_roll` / 身体 / 手臂 / 头发 / 泪眼 / 晕脸照常；V2 的拖动倾斜关掉（`set_drag(False)`）避免叠加。接住下落中的宠物时只有按在脸颊上才可拎或捏，按别处接住后松手照旧继续（受“放到任务栏”菜单开关控制）。
- **S3 过渡行为已删除**：拖脸/头发/身体/空白处不再挪窗口（单击仍戳，拖动后松手什么也不发）；肚子没在挠时不再转整窗拖动，停手(pause)只是 `release_tickle()`；脸颊横拉再远也只是捏脸，不再转整窗拖动。
- **台词与状态**：新增三语 `cheek_lift`（3 条，第一条“脸、脸不是把手啦！”/ “My cheek is NOT a handle!” /「ほっぺは取っ手じゃないってば！」）代替 `drag`，`state.drag_start(now, line)` 加可选参数，V2 窗口不变；晃晕以 V3 拎起的 `lift.dizzy`（来回 ≥24px 三次/2 秒，原 V2 是 40px）为准，`consume_shaken` 重写；`dizzy` 台词与 `drag` 同属 LOW 的“drag”类别，4 秒冷却内会被压掉（V2 同）。新增三语 `v3_lift_hint`：首次启动约 10 秒后说一次（被气泡门控挡住 30 秒后重试，说成功才写存档新字段 `v3_lift_hint_shown`，旧存档默认 False）；在脸颊以外按住拖动超过点击容差（窗口不动，新信号 `drag_ignored`）时 LOW 优先级再说，冷却 60 秒，每次按下最多一次，不写存档。
- **原型唯一改动**：`v3proto/lift.py` `move_lift(..., clamp=True)` 和 `Animator.move_lift(..., clamp=True)` 新增 `clamp` 参数，窗口版传 False（窗口位移远超实验台 ±240 rig 像素，限幅会让速度/倾斜变 0）；默认行为不变。
- **遮罩**：拎起期间（`animator.lift.active`）每渲染一帧重建；其余按“V2 帧（sx/sy/角度/跳跃）相对上次遮罩漂了多少像素”提前重建（`MASK_DRIFT_PX=3`，遮罩外扩 4px），其余仍 10 次/秒。拎起摇晃落地逐帧被裁像素 0（有测试）。
- **踩过的坑：摸头/敲头卡**（用户验收时发现，**与降帧无关**）。S3 测试都在“只有窗口、假时钟、鼠标事件时钟不前进”的环境里，测不出下面三个问题；改在“完整应用栈（控制器 + 气泡 + 爱心特效）+ 真实时钟”下复现（`NOPROF` 计时 + 事件循环 1ms 监视 + 卡顿时抽样主线程栈）：
  1. **鼠标每个移动事件都渲染一帧**：S3 的 `mouseMoveEvent` 末尾调 `_refresh`，鼠标 125～1000Hz 时每 16ms 帧渲染 2～16 次（摸头每帧 13～41ms，捏脸最高 136ms）。移除，动画交给 60 FPS 定时器；回归测试保证 400 个移动事件不触发渲染。
  2. **后台预热占锁让主线程白等**：摸头会让状态机进 happy，后台为 happy 合成 19 张眨眼帧（每张 ~45ms、持锁），而主线程每帧都调一次 `cheek.prepare`（该表情已完成时本来什么也不做，但包装函数先抢锁），于是每帧白等 16～260ms。修法：已完成的表情不抢锁；互动期间取消排队中的眨眼预热（`Prewarmer.cancel_blinks`），互动结束再补。
  3. **摸头时每帧重建遮罩**（我在 S3 修“落地头发闪”时引入）：判据里“按着鼠标”也算程序动作，摸头/捏脸时每帧调原生 `setMask`（~4～5ms）。改为按像素漂移判断。另外摸头每 40px 控制器调 `stop_motion()`，父类末尾同步渲染一帧（~10～15ms），手势进行中跳过；反应脸眨眼的补丁没算过时这次不眨（现算 ~50ms）。
  复测（完整栈、260 高、DPR1.5、预热完成后）：摸头每帧中位数 13～14ms → 7.3ms，P95 37～47 → 14.8ms，超过 33ms 的事件循环间隔 22～63 次 → 2 次；敲头中位数 9.3ms、P95 16.5ms。启动后约 5 秒内后台仍在预热，此时第一下摸头/敲头可能停顿（实测最长 ~440ms），属已知。
- **性能抽查**（320@1.5 拎起，`tools/v3_perf.py`，含每帧遮罩重建）：58.9 / 56.4 FPS，帧 P95 16.1 / 16.8ms，达标（≥50 FPS、P95 ≤20ms）。
- **测试**：`tests/test_v3_gestures.py` 增加拎起触发边界、窗口跟随、慢放停留/快甩下落、接住下落中的宠物、其它入口不挪窗口、`root_offset` 恒 0 与 V2 倾斜为 0、晃三次变晕并只报告一次、失焦、拎起全程不裁像素、控制器台词与提示冷却、存档兼容、四条卡顿回归；相关测试（gestures、display、pet_window、touch_actions、motion_update、idle_life、v3_lift、v3_cheek_lift、v3_proto、controller、state、lines）**533 passed**。全仓回归的 31 个环境相关失败不变，仍在 S7 建 junction 复测。
- **用户验收**：捏脸往上提挪窗口、倾斜/泪眼/晕脸、慢放停留与快甩下落、其余入口不能拖、点击仍戳、接住下落中的宠物、两种提示，均通过；摸头/敲头不卡。
- 隔离启动用的环境变量同 S2（`SHION_DATA_DIR` 用 `build/v3/integrate/s4/data-a|data-b`，`SHION_PORT` 47699/47698；B 另设 `SHION_V3_FPS30=1`）。

#### 2026-11-09：S3 捏脸 / 摸头 / 敲头 / 挠痒接入台词、好感、统计，用户真实窗口验收通过

- **做了什么**：V3 窗口改用 V3 命中测试（cheek/crown/face/head/belly/body，`_to_rig` 把窗口坐标按 V2 帧变换反算回 rig 坐标），`shion/pet_window.py` 不改，`V3PetWindow` 重写 press/move/release/focusOut/hover 光标。沿用既有信号，控制器/状态机几乎不动：捏脸 `gesture("cheek_pull")` 只发一次、松手 `cheek_release`；摸头顶 `patted`（每 40px，好感 +1 日上限 20、统计 pats 照旧）；挠肚子 `gesture("tickle")` 开始并每 4 秒重复、停手 1 秒后 `tickle_end`；肚子单击仍是普通戳（V2 肚子单击不发 clicked，V3 发，已告知用户）。
- **敲头顶**：只播 V3 敲头动画，新信号 `knocked(bool)`，**不发 `clicked`**（不算戳、无好感/统计）；1.5 秒内第 3 下为抗议。控制器 `_on_knock`：有周报邀请先消费，否则说 `head_knock` / `head_knock_stop`（LOW，4 秒类别冷却）。抗议句在第一句还显示不足 2.5 秒时会被 LOW_MIN_VISIBLE 压掉，未改优先级。
- **新台词**：`cheek_pull_combo`（10 秒内第 3 次及以后的捏脸，状态机滑动窗口计数，不存档），三语各 3 条；`head_knock` / `head_knock_stop` 三语现有文案启用。`cheek_lift` 留给 S4。
- **摸头/敲头区域**：只有 crown（hair_top/bangs/ahoge）；V2 是图片上 40%。用户在 160 高下测过，可接受。
- **踩过的坑 1：首次捏脸卡顿。** 捏脸素材（每表情首次约 100～130ms）和反应脸补丁（每张约 50ms）原来懒建，第一次捏脸整窗冻 ~108ms。修法：都放进后台预热，`_locked()` 整段持锁，主线程只在结果出来后用；首次捏脸帧 ≈13.6ms；预热完约需 3.5 秒。鼠标处理本身 hit_test P95 0.3～0.5ms，捏脸 move P95 ≈0.5ms。
- **踩过的坑 2：落地头发“闪”。** 用户怀疑头发角度在 0.05° 附近抖动导致仿射/网格路径来回切换，**逐帧记录不支持**：纯拎起摇晃落地头发角度全程 0（窗口拖动不驱动头发）；互动后衰减尾巴里每次路径切换都是单次穿越（只对应“互动尾巴结束”和“间歇轻摆开始/结束”），没有往返，所以**没加滞回**。真正原因是**窗口遮罩滞后**：遮罩最多 10 次/秒更新，落地压扁/回弹（sy 0.88→1.036）和拎起摇晃时轮廓每帧在变，最外沿像素被旧遮罩裁掉（160/200/320 高有被裁像素的帧 12/20/24 个，最多 21/282/1701 px）。修法：程序动作（`_program_active`：拖动/下落/跳/快速压扁）期间 V2 帧键变化就当帧重建遮罩，其余仍 10 次/秒（重建一次 P50 0.9～1.7ms，P95 ≤2.4ms）；修后三档被裁像素 0。逐帧对比在 `build/v3/integrate/s3/land/compare.md`。用户真实窗口确认不再闪。
- **测试**：新增 `tests/test_v3_gestures.py`（命中映射、捏脸/摸头/敲头/挠痒、拖动与点击、控制器台词与好感、新台词键、落地不裁像素、静止不每帧重建遮罩）；display 测试增加 30 FPS 开关。V3 与窗口相关（display、gestures、pet_window、touch_actions、motion_update、idle_life）65+174 条通过。全仓回归的 31 个环境相关失败不变，仍在 S7 建 junction 复测。
- 隔离启动用的环境变量同 S2（`SHION_DATA_DIR` 用 `build/v3/integrate/s3/data`，`SHION_PORT=47699`）。

#### 2026-11-09：S2 点穿遮罩、定位、改尺寸、换屏 DPR、性能优化，用户真实窗口验收通过

- **做了什么**：点穿遮罩按当前帧 10 次/秒更新并外扩 4px；气泡/菜单/面板按 V3 头顶锚点定位（与 V2 同位置同大小）；改尺寸与换屏 DPR 重建/复用渲染器（最多缓存 2 份）；帧间隔 16/33/66ms 分档，画面量化后没变就不重画；`tools/v3_perf.py` 在真实窗口里测 V2/V3 的 FPS 与 CPU，结果在 `build/v3/integrate/perf/`（`before-opt/`、`round1/`、当前为第二轮）。
- **外描边：已做、对比后用户决定不要，已整体移除**（`--v3-outline`、`outline` 参数、`add_outline`、`tools/v3_outline_compare.py`、相关测试）。选“移除”而不是“留函数不接入”：不接入的代码没有人维护和测试守护，还要多一个分支判断；需要时重做成本低（整数版算法见本次 S2 提交的 git 历史）。性能表和结论以无描边 v3 为准，`v3o` 行只作记录（旧 results.jsonl 里保留）。
- **踩过的坑 1：眨眼缓存。** `eye_scale` 是连续值，`HeadSurface.frames` 以它为键，眨眼的每一帧都未命中，整张头部重新合成 + LANCZOS 缩放约 45ms/帧，P95 因此很差。修法：`eye_scale` 量化到 0.05 一档（19 档，`shion/v3_prewarm.py`）；后台低优先级守护线程预热各表情睁眼帧和当前表情的眨眼帧，结果只在主线程写入缓存；缓存上限 24→64（`v3proto/surface.py` 唯一改动）；预热没好时先用最近的已缓存档位。
- **踩过的坑 2：待机头发常摆导致每帧走网格。** 待机时 6 缕头发一直在 ±2° 轻摆，而头部是一整张合成图，头发只能靠网格变形移动，只要任一头发角度非零就每帧跑网格变形（320@1.5 约 8～12ms/帧），待机 CPU 因此长期偏高；且无法用图层仿射代替（拆图层会在发缝露接缝）。
- **双路径方案**（`shion/v3_layers.py`）：头发静止（所有角度 round(角×10)==0）、无捏脸形变、无反应脸、无金星时走**仿射路径**（身体照旧 QPainter，头部用缓存帧整张平移/旋转，给 0.0001° 极小旋转避免 Qt 整数像素快速拷贝吞掉小数位移）；其余（头发摆动、捏脸、拍/敲/挠/拎起反应、金星）走原**网格路径**。待机头发改为**间歇轻摆**：每 6～12 秒摆一次、约 2.5 秒，0.6s 淡入淡出包络乘到 `sway_degrees` 上（互动时立刻满幅）。头发静止时待机 15 FPS、工作 20 FPS、睡着 15 FPS；眨眼与轻摆开始前后临时 30 FPS；头发在摆 30 FPS；互动 60 FPS。两条路径同姿态差：平均 <0.1/255，最大 ≤3（头转+躯干倾斜+整体旋转的极端组合最大 9，仅出现在拎起/挠痒尾声）。逐帧切换对比在 `build/v3/integrate/s2/switch/`。
- **新验收线**（用户 2026-11-09 确认）：互动 DPR1.5，160/200 ≥55 FPS 且计算+绘制 P95 ≤14ms；260/320 ≥50 FPS 且 P95 ≤20ms。待机：总 CPU ≤3% 且单核% ≤ V2 同尺寸同 DPR 待机的 2 倍。**工作场景 CPU 线改为：总 CPU ≤3% 且单核% ≤ V2 同尺寸同 DPR 的 idle 单核%**（V2 的 working 几乎不画，按 V2 working 比不现实）。320 lift、320 knock、200 lift(v3o) 超线幅度在测量波动内，判为通过（临界）。
- **结果**（真实窗口，无描边 v3；详见 `build/v3/integrate/perf/compare-round2.md`）：320@1.5 待机单核 54.6%（优化前）→50.0%（第一轮）→**17.8%**（V2 同档 22.0%），工作 51.9→48.5→**16.9**；待机全部通过，约 65% 的待机帧走仿射路径。工作场景有 2 项 v3 略超新线（160/DPR1 单核 8.52 vs V2 idle 7.42，200/DPR1 12.58 vs 11.43），超出 ≤15%；另有 2 项 v3o 记录行同样略超。未单独判定，随 S2 验收通过记录在案。互动 160/200 全部通过，260/320 全部通过或临界。第二轮只全测 idle/working（60 秒）并抽查 320@1.5 pinch/lift，其余互动沿用第一轮并在表中注明来源；V2/200/DPR1 的 pinch/tickle/lift 曾被手动拖动污染，不作对比依据。
- 测试：新增预热/量化/双路径/包络/帧率相关测试，`tests/test_v3_display.py` 全部通过；V3 与窗口相关（display、pet_window、windowing、v3_extract/reaction/slice）**201 passed、2 skipped**。全仓回归含 31 个环境相关失败（S1 干净检出同样失败：`test_process_sheets` 10 项缺 `assets/sprites/raw`、`test_install_hooks` 2 项缺 `.venv`、`test_connection_ui` 2 项，另有 `test_chat_remote_boundary` 15、`test_hook` 1、`test_pause_badge` 1 原因未确认），**S7 全仓回归前建 junction 复测并任务结束前单独解除**。
- 隔离启动用的环境变量：`SHION_INSTANCE_NAME`、`SHION_DATA_DIR`（`build/v3/integrate/s2/data*`）、`SHION_PORT`；用户验收了点穿、边缘点击、改尺寸、面板跟随、眨眼、头发间歇轻摆和路径切换。

#### 2026-11-09：S1 `--renderer v3` 入口与显示骨架，用户真实窗口验收通过

- `python -m shion --renderer v3`（运行与 `--snapshot`）用 V3 纸偶显示，默认仍为 V2，不写存档。新增 `shion/v3_display.py`（状态→V3 表情映射、纹理比例）与 `shion/v3_window.py`（`V3PetWindow(PetWindow)`，只换绘制，窗口属性/状态机/拖动下落/信号沿用父类）；`app.window_class()` 选窗口类。
- 映射：idle/working/neglect1/slump→neutral，happy/done/cheer→happy，proud→smug，stop→angry，dizzy→dizzy，neglect2→teary，yawn/collapse/sleep/bed/desk→sleep，drag→surprised，cheek_*→angry，tickle_*→happy；blink、jump_* 沿用底层状态表情。
- 尺寸：V3 可见身高对齐 V2 同档 idle（V2 不透明高度 480/512），窗口高度与脚底线相同；纹理比例 = 显示高度×DPR（320@1.5 为 0.32）。接触表与 V2 对照在 `build/v3/integrate/s1/`（`states-dpr1*.png`、`size-compare.png`、`metrics.json`）。
- 真实窗口用 `SHION_INSTANCE_NAME`、`SHION_DATA_DIR`（`build/v3/integrate/s1/data`）、`SHION_PORT=47699` 隔离启动，用户确认大小、固定表情、置顶与不抢焦点。
- 测试：新增 `tests/test_v3_display.py` 10 项通过；V2 窗口/截图相关 21 个文件 + V3 显示/镜像/原型：726 passed、5 skipped、2 failed。2 个失败在 `tests/test_connection_ui.py`，原因是 worktree 无 `.venv` junction（测试需 `<worktree>\.venv\Scripts\pythonw.exe`），与 S1 无关；**S7 全仓回归前建 junction 复测**。
- S1 限制（留给后续步骤）：手势仍是 V2 规则；遮罩只在状态切换时更新；固定 60 FPS 重绘；真实窗口 FPS/CPU 未测。

#### 2026-11-09：S5a 右侧鼓脸颊验证快照，用户验收通过

- 实测发现可见的脸画在刘海之上的脸部底板（face plate）里，只镜像 `head_skin` 几乎看不到效果，左侧还会露洞。实际做法：镜像 `head_skin` 和干净脸部底板（轴为两眼中线，`mirror_sum=1041`），鬓发上下顺序对调；旧左脸颊在发片里的残留用现有去描线遮罩（8 表情并集）清掉，露出垫底头发；刘海尖的原稿恢复避开新鼓脸颊区域。头发、刘海、花饰、发带、五官、身体不镜像。
- 捏脸接缝真因：右侧表情底板被放回了原底板位置，整体偏移约 34px，腮红一半落在脸颊贴图外（已修）。右侧 8 个表情的捏脸贴图统一取自镜像底板本身，表情只覆盖眼和嘴。修后右侧拉伸与左侧质量一致。脸颊外侧零星碎发描线仍在，桌面尺寸下不可见，用户决定不处理。
- 代码：新增 `v3proto/mirror.py`；`Rig(cheek_side='right')`；`Cheek` 在运动计算前后做坐标反射（姿态里的拉伸仍按左侧语义，外拉为负 x）；快照参数 `--cheek-side right`（仅快照）；对照工具 `tools/v3_mirror_check.py`，输出 `build/v3/integrate/mirror/{left,right}-contact.png`。左侧行为不变。
- 测试：新增 `tests/test_v3_mirror.py` 7 项；V3 相关 294 passed（日志 `build/v3/integrate/v3-all-after-mirror.log`）。
- **未做，归入 S5**：拎起倾斜方向随侧取反；窗口内鼠标命中、拉伸方向、换边时机与眨眼过渡。

### V3 第 0 步、第 1 步（已归档）

- 原型阶段（2026-11-05～11-09，`feature/v3-rig`）的完整记录已搬到 [progress-archive/2026-11.md](progress-archive/2026-11.md)。

### 2026-11-08 V2.2 真机验收与本地提交

- 用户确认通过：仅 Claude 聊天工作时，工作遥控整组置灰、tooltip 正确、无暂停标记；Claude 聊天与 Claude Code 同时工作时只暂停 CC，聊天仍显示工作中，气泡说明作用范围。
- 用户此前已确认连接成功、中文长任务自然触发通过。
- 未专测，转入日常使用中验证：多 CC 逐个继续、英日自然触发、英日气泡、断开后配置恢复。以上项目不记作本轮已通过。
- 下一步为日常使用中验证上述四项；若出现漏调、误暂停或配置恢复异常，按实际现象记录并修复。
- 本轮仅提交 V2.2 聊天联动、品牌/台词池、遥控隔离与对应测试和记录。工作区另有敲头/摸头动画改动，留待对应任务处理。
- 全量测试当前工作区：2344 passed、10 skipped、2 条既有 Pillow getdata 弃用警告，退出码 0，耗时 716.16 秒；日志在忽略目录 build/v22-acceptance-full-20261108.log。另用暂存版控制器运行聊天/配置/遥控/菜单/调度回归 192 passed，确认分片暂存后的控制器通过这些回归。暂存区 check_private.py 与 git diff --cached --check 通过。用户授权本地提交，不 push。

### 2026-11-08 遥控隔离修复开发包已替换，待人工验收

- 按用户授权使用当前未提交工作区构建目录包，依赖版本匹配，沿用 build_environment；bundle_smoke 110 项通过。打包版 Observer stdio 与上次响应相同且 stderr 为空；打包版聊天 MCP 隔离烟测与源码遥控边界回归共 29 passed。141 个构建输入文件在构建后哈希核对未变，现有 ZIP 哈希未变，未生成 ZIP。
- 新目录包 230 文件，新 exe SHA-256 为 00ce9f524ec3dc5451de5b25868e4446cd994704962cc83668e7b8e47db3ee7d。已原地替换 D:\desktop\tools\Shion-dev；旧目录保留为 D:\desktop\tools\Shion-dev-before-chat-remote-20261108。
- 用户先退出诗音本体，随后仍有 2 个 Claude 聊天 MCP、4 个 Codex Observer 占用旧目录。等待客户端自然退出后，后台替换器于北京时间 2026-11-08 11:05:34 完成两个目录改名，各一次成功，没有强制结束进程。
- 替换器核对旧目录、暂存目录、Claude/CC/Codex 配置哈希、联动开关及 ZIP；新安装和旧备份各 230 文件逐个哈希验证一致。用户重新打开本聊天后再次只读核对两份完整目录及安装 exe 哈希通过。配置哈希未变，v2_scheduler_enabled=false、claude_link_enabled=true；现有 ZIP 未变，未生成 ZIP。证据和最终状态 complete 在忽略目录 build/chat-remote-replacement-20261108/status.json。
- 本轮未改产品代码、未提交、未 push。真实客户端遥控隔离验收仍待新版安装后进行。

### 2026-11-06 V2.2 聊天与 CC 遥控隔离修复，待人工验收

- 用户真机发现只有 Claude 聊天活动时仍可点暂停，且会误设 CC 全局暂停。修复前查询实际运行实例的零等待检查点，返回 paused=false、stop=false：当时没有该次误点遗留的全局暂停，无需清理。暂停仅存于内存；旧版再次误点可在诗音里点“继续”解除。
- 工作遥控只以 CC 的实际工作、检查点等待、待授权判断可用性；无 CC 活动整组置灰（包括已结束轮次的继续），三语 tooltip 说明聊天无法从诗音暂停，应在 Claude 里点停止。暂停执行入口再次检查活动及目标，过期菜单不能为聊天或已结束的会话设置暂停。无 CC 活动的遗留标记在同步时解除。
- 并行聊天保留工作显示，CC 的暂停请求/检查点气泡三语说明只暂停 Claude Code，聊天仍在继续；聊天工作中时检查点标签/面板明确写 Claude Code，面板行只包含 CC。聊天 need_input 不进入 CC 授权队列，真实 CC 授权保持独立。
- 多会话回归另发现并修复：全局暂停后快速逐个继续，已放行会话在检查点 2 秒宽限期内仍被算作其他等待者，可能残留全局暂停；现在只把仍被暂停的等待者计入，全部继续后新 CC 检查点直接放行。
- 新增 28 项隔离边界用例，覆盖三语、静音/隐私、调度开关、先暂停后聊天、旧菜单、遗留标记、单会话/多会话/旧 hook、独立 CC 授权。菜单基线只刷新 21 个 menu_sha256，其余状态/计数/精灵字段逐项核对未变。遥控及调度相关回归 201 passed；补充边界与逐个继续回归 30 passed（有重叠）。全量首轮 2296 passed、10 skipped、1 failed、2 条既有 Pillow 弃用警告；唯一失败为旧“空闲时点好评”断言，已按整组置灰规则先建立 CC 活动，该用例包含在上述 30 项补测中，再次 --lf 复跑 1 passed，退出码 0。没有宣称重新跑过全量全绿。日志在忽略目录 build/chat-remote-*.log。
- 工作区全部 24 个修改/新增文件使用 check_private 的扫描器检查，0 命中；默认暂存区扫描及 git diff --check 通过。
- 待人工验收：①仅聊天工作时遥控全灰、tooltip 正确且不出现暂停标记；②聊天与 CC 同时工作时暂停 CC，聊天仍显示工作中，气泡说明作用范围；③多 CC 全部暂停后逐个继续，新 CC 检查点不会被卡住；④只有 CC 时暂停/继续/中断及真实授权仍正常。
- 本轮尚未打包或替换运行实例，未提交、未 push；按约定在人工验收通过后再本地提交。

### 2026-11-06 V2.2 开发包已替换，待人工验收

- 按用户授权，用当前未提交代码经 build_environment 构建目录包，依赖版本匹配，bundle_smoke 110 项通过。Observer stdio 与此前替换响应一致；聊天 MCP 初始化、工具列表、working / need_input / done 五个响应的隔离烟测通过，stderr 为空。
- 用户退出诗音后，旧包 Observer 仍由 Codex 占用；用户完全退出 Codex 后，后台替换器于北京时间 2026-11-06 07:13 完成两次目录改名。没有强制结束进程。新包与旧包各 230 文件逐个哈希核验一致，旧包保留为 D:\desktop\tools\Shion-dev-before-v2.2-20261106。
- 新 exe SHA-256 为 150cca18d385064a4e188d5297a1b9774e1d65ee7d784c8123bd9ba5df7153ff。配置哈希核对通过，存档开关 v2_scheduler_enabled=false、claude_link_enabled=true。既有 ZIP 哈希一致，未生成 ZIP。
- 证据在忽略目录 build/v22-replacement-20261106/。实际客户端聊天连接和三语自然触发仍待人工验收。按用户要求未提交、未 push。

### 2026-11-06 V2.2 步骤 2 实现，待人工验收

- 按用户要求更新品牌边界。三语关于页只保留诗音介绍，README 非官方声明保留。desktop_chat_working / need_input / done 从 UI 单句迁入台词池，三语每类两句，中文逐字采用用户给定文案，英文和日文同义翻译。复用 Lines.pick 连续去重。
- 新增「AI 连接 → Claude 桌面版」的连接、断开和个人偏好复制。探测 LOCALAPPDATA 的 Claude-Data 档案与 APPDATA 传统路径，但文件存在仅作提示。首次连接由用户通过 Claude 开发者设置的「编辑配置」确认实际文件并选择，须先从托盘完全退出客户端。本轮未验证自动判定活动档案，当前仍需手动核对文件。
- 配置事务复用步骤 0 的字节插入/删除思路：先创建独占备份，再核对原字节并替换，写后回读。原配置无后续变化时断开逐字节恢复；有其他变更时只删未修改的 shion 项；同名冲突、重复 JSON key、损坏配置及已改过的自身条目均拒绝覆盖。备份保留至断开成功，可恢复写入中断。比较与替换之间仍存在外部写入的短暂竞态，操作前必须退出 Claude。
- 三语 README 补充连接、退出重启、个人偏好、工具列表核验及漏调/超时限制。自动化测试隔离 LOCALAPPDATA / APPDATA，没有修改实际客户端配置。
- 验证：首轮全量 2251 passed、10 skipped、2 warnings，唯一失败为旧菜单断言，已修正。随后配置/台词/控制器/菜单/调度回归 195 passed，新增三语菜单操作与剪贴板复制 3 passed，配置与台词专项 50 passed。菜单基线仅更新 21 个 menu_sha256，其余字段核对一致。全量通过数不宣称已复跑全绿。
- 待人工验收：①三语菜单与 working/need_input/done 气泡，每类随机切换，静音与隐私模式；②在隔离测试配置验证连接、退出重启、客户端工具列表和 MCP 上线；③断开后重启，条目消失且其他配置保留；④英日偏好分别做一个长任务与一个短问答，need_input 单独显式调用。真实配置操作应在验收时单独确认范围。
- 当前未提交、未打包、未部署、未 push。按 CLAUDE.md 在人工验收通过后再更新验收结论并本地提交。

### 2026-11-05 V2.2 步骤 1 人工验收通过

- 正式 `--chat-mcp` 已接入“Claude 聊天”观察来源。沿用探针工具说明和 instructions；初始化上线、stdio 关闭下线。工具通知最多等待 0.4 秒，通道失败仍向 Claude 返回成功。任务等待 15 分钟后静默回空闲。
- 最终全量测试 2252 passed、10 skipped、2 warnings。首次演示包因 QtCore DLL 加载失败而提前退出；按项目净化构建环境重新打包后，通过离屏截图及真实窗口演示。
- 在隔离存档中用同一测试 EXE 启动桌宠和 MCP，正常、隐私两遍均依次显式调用 working、need_input、done，再关闭 stdio。用户确认气泡、等待与完成提醒、隐私隐藏任务名的表现通过。真实 Claude 配置未改动。
- 下一步为步骤 2 方案 A：实际配置探测、受保护的连接与断开、菜单、三语个人偏好及复制。英日译文的自然触发各测一个长任务和一个短问答；need_input 仅作显式验收。

### 2026-11-05 V2.2 步骤 0 最后一轮：Claude 个人偏好

用户在个人偏好中保存原句：“做需要用工具或耗时较长的任务时，开始前先调用 shion_working，完成后调用 shion_done；简单问答不用调用。”沿用上轮同一探针。每题新开聊天，用户报告任务结果及弹窗情况，按每题起止的 JSONL 字节位置核对工具调用。

| 模型 | 第 1 题联网、第 3 题运行代码并绘图 | 漏 working / done | 第 4 题算术、第 6 题常识 | 误调 |
| --- | --- | --- | --- | --- |
| Sonnet 5.5 | 2/2 均依次调用 working、done 各一次 | 0 / 0 | 两题均无调用 | 0 |
| Opus 5.5 | 2/2 均依次调用 working、done 各一次 | 0 / 0 | 两题均无调用 | 0 |

八个有效用例均无确认弹窗，共收到八次工具调用。Sonnet 第 3 题首次执行时用户误删了偏好规则，该次无调用，单列为排除样本；表中计入恢复原句后的重测。首次实验中 Sonnet 的两个无偏好长任务均漏调，本轮有偏好时四个长任务均完整调用。两轮之间做过显式调用授权，题目也有差异，无法把改善单独归因于偏好。日志证实 working 在 done 之前，未独立测量它们相对实际工具执行或最终回复的精确时点。本轮未覆盖 need_input。

收尾时确认 Claude 已完全退出，实际配置按本轮登记前的备份逐字节恢复，SHA-256 一致（`23b8e2d6…55d28`）。已核验配置中无 shion-probe，剩余聊天探针进程为 0。此轮仅更新实验记录。

### 首轮探针与原有进度

- **2026-11-05 V2.2 步骤 0 探针实验收尾（本地提交，不 push）**：固定使用用户报告的 **Sonnet 5.5**。探针进程及客户端工具列表确认可用后，实际联网答复、生成 PPT 文件两个长任务均无自动调用：自动调用覆盖 **0/2**，漏 `shion_working` **2 次**、漏 `shion_done` **2 次**，共 **4 个预期调用缺失、影响 2 个任务**。最初写错配置位置的尝试排除在这两个有效样本之外。连续两次未调用后缩短测试，第三个长任务和三个短问答未执行，故**短问答误调次数未评估**，`shion_need_input` 自然调用亦未验证。随后单独做显式连通对照：用户报告出现确认弹窗，日志实际收到 working（task 为“连通测试”）和 done，各一次，证明通路可执行；这次不计入自然调用成功率。两例说明当前原文 instructions/工具说明不能作为可靠自动联动的验收依据，不外推为模型永远不会调用；也未验证授权后的后续自然调用是否改善。说明原文未改，未继续开发步骤 1/2。
- **V2.2 安装调研结论**：优先建议方案 A，且必须先探测实际配置位置。[MCPB 规范](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md) 将 binary 描述为自包含程序；[官方校验器](https://github.com/modelcontextprotocol/mcpb/blob/main/src/node/validate.ts) 检查包目录下的 entry_point 文件存在。[配置生成源码](https://github.com/modelcontextprotocol/mcpb/blob/main/src/shared/config.ts) 允许 command 使用用户配置变量，说明外部路径可以被表达，但不能据此证明 Claude Desktop 接受不带包内入口的 binary 扩展。方案 B 按携带入口程序与依赖评估；“只指向已安装 Shion.exe”的标准支持尚未证实。本步只查资料，未制作或安装 .mcpb。

- **V2.2 实现与验证**（`feature/v2.2-chat-mcp`，从本地 `master` 派生）：新增仅写本地 JSONL 的 `--chat-mcp` 探针，三个工具及 instructions 使用用户给定原文；源码和打包版均不加载 Qt、不连接诗音，task 原文保留，schema 标注 20 字但探针允许记录超长字符串。16 项专项、整包自检 110 项、移除 Qt 副本的 stdio 验证通过；全量复跑 `2247 passed, 10 skipped, 2 warnings`，直接记录 Python 退出码 0。前一轮相同通过数但外层退出码 1，原因未查明；默认临时目录权限失败的初次测试也保留在忽略目录日志中。仅生成独立测试包，未替换已安装 Shion。
- **V2.2 配置恢复已核验**：本机实际配置位于 `%LOCALAPPDATA%\Claude-Data\claude_<后缀>\claude_desktop_config.json`，不在原先假设的 `%APPDATA%`；**一键连接必须先探测实际使用的配置文件**。安装前确认无 Claude 进程，备份后仅按字节插入 `mcpServers.shion-probe`，其余字节不变。实验结束后用户完全退出 Claude，再次确认无进程；实际配置恢复后的 SHA-256 与原始备份完全一致（`23b8e2d6…55d28`），无需合并并发内容，探针条目已移除。旧 `%APPDATA%` 临时配置此前已按哈希撤回，目前仍不存在。已有 mcpServers 合并、BOM/空白/转义保留、并发新增项保留及拒绝删除被改过的探针条目均通过隔离验证。备份、原始日志、配置事务和测试包只保存在本机/忽略目录，不入库。
- **V2.2 下一步**：本轮按缩短样本结束步骤 0 实验，未满足原定 3 长 + 3 短完整验收，不开始步骤 1/2；如继续研究，应另行验证首次授权后自然调用是否改善，以及短问答误调、need_input 与不同模型的表现。真实客户端重启后的卸载观感未验证，配置恢复已按字节核验。

- V2.1 基线分支 `master`（本地 V2.1 开发）；v1.0.1 hook 延迟热修、调度 GUI 审查修复、菜单 Claude Code 标名和 v2.0.0 发布前安全修复均已合并。2026-11-01 已替换本机 Shion-dev 开发预览包（安全修复版）；未 push、未发布，默认关闭的调度能力不等于已启用或完成人工验收。
- 阶段 1 v3 全局安装已完成，MCP 与七项无 matcher Hook 保留；已安装 Shion-dev 更新为菜单标名开发包（替换记录核验 228 文件）。替换记录确认配置哈希未变，旧包保留为 `Shion-dev-before-menu-label-20261030`；阶段 1 仅部分通过人工验收。旧会话 Observer 异常退出后自动恢复未证明，新开 CLI 会话恢复已有证据。
- 阶段 2 P1～P5 核心、2 秒心跳/10 秒租约及 GUI 适配已完成隔离开发。`v2_scheduler_enabled` 默认 false，没有普通用户菜单开关；ChatGPT 仅观察，无控制入口；Claude 原授权/暂停/继续/中断保留。真实 Claude 缺可靠 turn_id，真实前台缺完整任务绑定，生产端缺可信 coverage；完整身份与仲裁能力仍主要是合成证据。Work 未开发。
- V2.1 第 2 步本轮全量（2026-11-03，修正前）：`1 failed, 2147 passed, 9 skipped, 2 warnings in 643.42s`，日志 `build/stamina-full.log`。唯一失败是旧安装提示测试使用不存在的示例程序路径，被新增安装前校验拒绝；已改用有效路径，单独及后续专项复核通过。不是全量全绿；后续改动按下方专项/打包验证记录，未再次全量。较早的中断时序、ZIP 替换失败记录保留在各日摘要，不视为已修复。
- 分支 `feature/menu-claude-label`（从 `4c4db02` 派生，功能提交 `81b8361`，交接提交 `a4edba0`）已快进合并到当前分支，分支保留、未 push；菜单标名已随本次 Shion-dev 开发包替换部署，详见下方 2026-10-30 记录。
- 分支 `feature/menu-parity`（从 `dc9fe3d` 派生）：右键菜单 Claude Code / ChatGPT 连接管理对齐，并新增 Claude 的“临时关闭联动”。未合并、未部署、未 push；本分支全量结果见下方 2026-10-30 记录。
- 分支 `feature/remove-codex-autolaunch`（从 `fad0e3a` 派生）：删除 Codex 新开会话自动拉起诗音，保留 Claude 拉起、单实例互斥锁和 Codex 窗口层级跟随。未合并、未 push，详见下方 2026-10-31 记录。
- 分支 `feature/remove-face`（从 `5062919` 派生）：删除“朝向鼠标”动作并停用 turn 帧，待机动作只剩小跳 : 表情 = 1 : 2。2026-10-31 已快进合并到当前分支并部署到 Shion-dev，分支保留、未 push，详见下方 2026-10-31 记录。
- 分支 `feature/per-session-remote`（从 `5062919` 派生）：工作遥控四个按钮按会话区分，多个会话同时停住时用检查点面板分别继续/结束。2026-10-31 已合并到当前分支（合并提交 `7abd815`）并部署到 Shion-dev，分支保留、未 push，详见下方 2026-10-31 记录。
- 分支 `feature/session-labels`（从 `e5fee12` 派生）：同一项目多个会话时，工作遥控菜单和检查点面板用各会话的第一句话摘要区分。2026-11-01 已快进合并到当前分支（`4ecaaaa`）并部署到 Shion-dev，分支保留、未 push，详见下方 2026-11-01 记录。
- 2026-11-01 本机 Shion-dev 先替换为 `4ecaaaa` 的开发包（旧包 `Shion-dev-before-session-labels-20261101`），同日再替换为 `b016547` 的安全修复开发包（220 文件），旧包保留为 `Shion-dev-before-security-20261101`。
- 分支 `feature/v2-security-fixes`（从 `1500086` 派生）：v2.0.0 发布前审查的 3 条应修 + 2 条小问题和复审第二轮（hook ↔ 服务端令牌、令牌绑定诗音进程、独占绑定、ChatGPT 状态显示时效、按会话中断共用进程保护、prompt_head 读不到存档不发）。2026-11-01 已快进合并到当前分支（`f8ec0a6`），之后追加 bundle_smoke 修正 `b016547`；worktree 已移除，分支保留、未 push，详见下方 2026-11-01 记录。
- 2026-11-01 v2.0.0 发布准备（2026-11-02 已快进合并到本地 `master`、打包、打本地标签；未 push、未发布）：版本号改为 2.0.0；三语 README 补 ChatGPT 只读观察、临时关闭联动、AI 连接菜单新结构、工作遥控选会话、同项目第一句话区分、诗音没开时不拖慢 CC、已知限制和隐私说明；新增 6 张菜单截图；发布说明在忽略目录 `build/release-notes-2.0.0.md`。详见下方 2026-11-01 记录。2026-11-02 追加：ChatGPT 未安装时顶层只显示“ChatGPT：未安装”、子菜单活动显示“—”；6 张菜单图改为原生 Windows 11 风格重新渲染。详见下方 2026-11-02 记录。
- 公开稳定版为 **v2.2.0**（2026-11-11 发布，标签指向 `e974526`）：https://github.com/iLLyaaaaaa/shion/releases/tag/v2.2.0 ；上一版 v2.1.0（2026-11-04，标签指向 `ca9df3f`）；更早 v2.0.0（2026-11-02，标签指向 `0034dbb`）、v1.0.0；私有备份仍含旧历史。历史改写后的哈希以当前 Git 为准，旧报告的失效哈希仅作决策记录。
- **2026-11-04 V2.1 发布前收尾**（`master`，本地提交、未 push）：①周报 token 标签三语改为 Claude Code 口径（en 输出格缩成 `CC OUTPUT`，否则被截断），有 7 天额度时额度行旁加小字“含聊天等全部用量”（`weekly_quota_note`）；`test_lines` 把 `weekly_total/weekly_output` 列为允许出现 Claude Code 的文案。②statusLine 串联：原命令成功（返回码 0 且有输出）后把输出原子写入 `%APPDATA%\Shion\statusline-last.bin`，超时/失败/异常时输出这份缓存；断开连接时删除缓存和内容为 `{}` 的记录文件。这也缓解了“没有 Git Bash 的机器首次刷新丢状态栏”的边界。③`UsageScanner.scan` 扫描后移除缓存里已不存在的 jsonl 条目。④`tools/make_media.py` 输出路径 relpath 跨盘抛 ValueError 时退回绝对路径。⑤周报统计格默认高度 124→118，柱状图高度上限 320→520，多出的空白归柱状图（预览数据里没有富余，版面不变）。全量 pytest：首轮 `3 failed, 2207 passed`（失败均为上述文案规则测试，已改），改后 `test_lines` 全过。下一步：从新提交打包到暂存目录并挂等待替换（见下方记录）。

- **2026-11-04 V2.1.0 发布准备第 0 步：7 天额度最后已知值**（本地提交、未 push）：存档可选字段 `seven_day_last = {value, resets_at, at}`（无会话标识），收到未过期 seven_day 即更新，数值/重置时间变化或满 10 分钟才写盘；双击状态的 7 天行改用它，超过 5 分钟附“（N 分钟/小时/天前）”，过 resets_at 隐藏；5 小时额度仍只用内存新鲜值，不按 token 推算（spec 已写原因）。原测试“7 天值 73→70 不写盘”改为写盘但不重绘周报。全量 `2214 passed, 8 skipped`，日志 `build/v210-step0-full.log`。下一步：版本号 2.1.0、配图、三语 README、发布说明、审查。

- **2026-11-04 V2.1.0 发布准备：版本号、配图、README、发布说明、审查修复 A–G**（本地提交、未 push）：版本号改为 2.1.0（exe 版本资源 2.1.0.0）；`make_media.py` 新增周报卡片和体力四档两组合成图（三语，隔离目录生成，旧 7 张不变）；三语 README 新增「诗音周报」「体力」两节，并更新 statusLine 接管、隐私、已知限制、卸载；发布说明写在 `build/release-notes-2.1.0.md`。reviewer 和安全审查之后，用户选择修 A–G：A shell 查找不搜 cwd（Windows 的 `shutil.which` 会先查当前目录；PowerShell 固定用 System32 里那个，`CLAUDE_CODE_GIT_BASH_PATH` 必须是绝对路径）；B statusLine 被改过时也能断开（hooks 照删，别人的 statusLine 原样保留并提示，损坏的记录改名成备份）；C 称号表坏了用内置兜底；D 原命令放进 Job Object，超时时整个进程树一起结束，输出上限 64 KB；E 缓存按项目目录哈希分开，失败时删 tmp，断开后不再写回，断开时全部清掉；F 单个 jsonl 读不了就跳过（保留旧统计），读到一半出错整次放弃、不写缓存；G 精确识别诗音自己的 statusLine。H–K（备份累积、扫描整份复制、probe_chat 本地日志、每次刷新新进程）留到以后。
- **2026-11-04 v2.1.0 已发布**（用户同意后推送）：`master` 快进 `22282d4..ca9df3f`，注释标签 `v2.1.0`（`dfb95fa` → `ca9df3f`），Release「Shion 2.1.0」为 Latest，附件 `Shion-2.1.0-win64.zip`（46369115 字节，SHA-256 `a59c1c5b…8f925`），说明来自 `build/release-notes-2.1.0.md`。推送前检查：范围内 15 个提交与标签的邮箱均为 noreply；正则扫描整段 diff，无密钥或个人信息（未装 gitleaks）；无大文件；`ls-files -ci` 为空。全量 `2233 passed, 8 skipped`，bundle 自检 110 项通过，exe 版本 2.1.0。远端核对：`ls-remote` 的 master 与本地 HEAD 一致；仓库 Public，默认分支 master；远端文件列表与本地 `ls-tree` 完全一致（262 个文件）；重新下载的附件 SHA-256 与本地一致。`gh release create` 第一次返回 HTTP 500，核实没有残留的半成品 Release 后重试成功。
- 下一步由用户决定：H–K 优化；从 2.0.0 升级后重新连接，并在真机验收 statusLine 串联（含超时结束进程树、按项目缓存）；桌面版撞限额倒地仍缺真实样本。
- 踩坑：`taskkill /T` 每次约 1.2 秒，状态栏等不起，改用 Job Object；`cmd /c` 遇到 `list2cmdline` 产生的 `\"` 会解析错，进程树测试只用不带空格的路径。

### 本分支提交现状（相对本地 master，按拓扑日期顺序）

| 提交 | 当前作用与状态 |
| --- | --- |
| `e6e3865` | 全局生命周期观察 MVP；已由后续精简方案、事务修订及租约扩展演进 |
| `fe78a25` | 全局安装审查基线记录，保留历史边界 |
| `5dc9eda` | 精简安装、便携 MCP；替代独立 ACL 存储方案 |
| `c847994` | 安装事务、Hook 信任变化保留及精确卸载加固 |
| `c6889c3` | Observer 租约与独立多任务调度核心，已接开发 GUI |
| `ce732f2` | Windows ACL 继承规范化测试修复，已保留 |
| `a55825f` | 菜单整合与默认关闭的 GUI 接入，后续审查修复已应用 |
| `1f54cb6` | hook 未运行快速退出与连接熔断热修；已由合并提交接入 |
| `ef1149a` | 观察空档恢复、中性待机、Claude 独立连接行、切换与冲突降级修复 |
| `3548f23` | 原阶段 1 待验收记录保存；本次原样转入月度归档 |
| `c0e7482` | 合并热修；隐私扫描冲突和进度记录冲突已解决 |
| `9ba3e66` | 合并验证与逐提交隐私补扫报告，现迁入 experiments |

详见 [核心](experiments/shion-v2-phase2-core.md)、[GUI](experiments/shion-v2-phase2-gui.md)、[审查修复](experiments/shion-v2-scheduler-review-fixes.md)、[热修合并与隐私补扫](experiments/shion-v2-merge-hotfix-report.md)。旧热修提交 `1f54cb6` 的虚构目录测试字面量曾被新扫描规则命中；合并版已修正，未改写历史，不宣称历史每个快照都扫描通过。

## 正在进行的阶段与下一步

- **2026-11-03 V2.1 周报真机验收问题修复（用户验收真实数据预览通过，本地提交，不 push）**：窗口按实际尺寸直接重绘、深色按钮、默认上周可切本周、本周进行中不评称号、摸鱼周改按 token 天数、空计数提示、数字取整、`<synthetic>`/全 0 不计未计价。详见下方 2026-11-03 记录；真机观感按清单验收。
- **2026-11-03 V2.1 第 2 步开发完成（代码及合成预览已验收，本地提交，不 push）**：statusLine 串联、配置原值恢复/冲突保护、认证额度接口、终端四档与 hook 两档、状态气泡和周报额度峰值已接通；沿用现有替代图。第 1 步已提交 `6d6801f`，未 push。第 2 步计划、代码和合成预览均已获用户确认；本轮只用隔离 HOME / APPDATA / CLAUDE_CONFIG_DIR 与合成数据，未读真实对话，未修改真实配置或替换已安装 Shion-dev。用户已授权本地提交；下一步由用户安排真实接入验收或第 3 步新图，不自动改配置、部署或开始新步骤。
- 当前是阶段 2 开发预览、阶段 1 人工验收暂缓；暂缓不阻塞独立开发，也不代表阶段 1 全部验收通过。
- **v2.0.0 已发布（2026-11-02）**：https://github.com/iLLyaaaaaa/shion/releases/tag/v2.0.0 ，详见下方发布记录。原定的三项发布前人工专测（立即中断后工具进程是否结束、Codex 配置断开再重连、真实干净环境解压运行）没有做，改为**发布后日常使用中验证**；Codex 配置的安装/卸载/冲突已有隔离自动测试，但不代替真实 Codex 客户端里的断开再重连。
- 下一步由用户决定：日常使用中留意上面三项和下方清单；`test_real_process_tree_is_terminated` 满载时失败的根因仍未确认。
- 更正（2026-11-01 核对 `git branch --merged`）：`feature/menu-parity`、`feature/remove-codex-autolaunch` 均已在当前分支历史里，上方“未合并”的描述已过时；`feature/remove-face`、`feature/per-session-remote` 已合并并部署，真机验收按下方清单在日常试用中进行。
- 普通用户开关开放前，先处理下方全局 `ledger.uncertain` 恢复遗留；不得用心跳、重复包或新 turn 结束推断旧任务成功。真实身份、前台绑定、coverage 和人工权限能力必须各自有证据。（更正 2026-11-01：这个粘滞标志原先也让默认配置下的 ChatGPT 菜单“活动”一直显示“待确认”，不只影响调度器；`feature/v2-security-fixes` 已给显示层加时效，调度器语义仍是遗留。）
- `feature/v2-security-fixes` 已合并并部署到 Shion-dev；bundle_smoke（99 项）和隔离实例验证已通过，剩余真机项按下方清单在日常使用中验收。

## 未完成的人工验收清单

以下是当前交接清单；历史原文中的 125 条未勾选明细全部留在月度归档（包括后续版本已取代的旧方案/旧计划，不自动改勾）。需要执行某项时用 `rg -n '关键词|\[ \]' docs/progress-archive/2026-10.md` 定位对应小节，并以最新实现为准。

V2 进入日常试用阶段，人工验收以日常使用中的反馈为主；平时碰不到的项目（立即中断后工具进程是否结束、Codex 配置断开再重连、干净环境解压运行）原定发布前专测，v2.0.0 发布时未做，改为发布后日常使用中验证。

- [x] 3.5.1 真机验收——2026-12-02 前三项用户在打包版上看过确认，其余用户说不用继续测（见顶部记录）（先从托盘退出诗音，用了聊天联动还要退出 Claude 桌面端，再在资源管理器里双击 `build/3.5.1/start_replacer.cmd`；从 3.5.0 升级不用重新连接）
  - [x] 桌面端 Code 标签：让 Claude 建 3 项清单、做完 1 项就停下来问你 → 芯片 ⏸ + `1/3`，诗音说新台词；回答后继续做完 → 绿 ✓ + `3/3`，说“做完啦”。
  - [x] 没有清单的普通一轮 → 照旧绿 ✓。
  - [ ] ⏸ 芯片能点击移除、能被“全部清除”清掉；悬停多一行“还剩 n 项”。
  - [ ] 三种语言各看一次悬停和台词。
  - [ ] README 的 GIF 在 GitHub 页面上正常播放（推送后看）。

- [x] 3.5.0 真机验收——2026-12-01 用户装上打包版后回复“推”，按整体通过处理，**下面各项没有逐条回报**（先从托盘退出诗音，用了聊天联动还要退出 Claude 桌面端，在资源管理器里双击 `build/3.5.0/start_replacer.cmd`；从 3.4.0 升级不用重新连接）
  - [ ] 终端 CC 和桌面端 Code 标签各一次：Claude 改文件时诗音在打字，节奏自然、不机械；改完停下。需要授权的修改，点同意后也能看到打字。
  - [ ] 读文件出书、搜索出放大镜、跑命令出终端、联网出望远镜；子代理 / MCP 不出道具。
  - [ ] 连续读好几个文件时气泡不闪烁、不反复弹。
  - [ ] 诗音拖到屏幕左右两边：气泡跟着换到远离边缘的一侧，不压花饰、不被屏幕边裁掉。
  - [ ] 工具超过 20 秒：有道具时嘟嘴加道具，没有三个点；子代理长时间运行时出三个点。
  - [ ] 等授权（黄色）时不打字、不出气泡；授权后恢复。
  - [ ] 拖动、捏脸、敲头时打字和气泡立刻停；松手后恢复。
  - [ ] 活跃度“安静”：只剩低头，不打字、没有气泡。
  - [ ] 关掉“工作时的小动作”：回到 3.4.0 的样子。
  - [ ] Codex / ChatGPT 工作时：不打字、没有气泡。
  - [ ] 失败后缩、成功点头、哈欠和打字 / 气泡衔接自然。
  - [ ] 桌面端建多步清单，让 Claude 做到一半停下来问问题：芯片进度和桌面端清单一致，不会变成全部完成；全部做完后显示全部完成。

- [x] 3.4.0 真机验收——2026-11-30 用户完成（桌面端清单、子代理、隐私逐项确认；其余项回复“其余都通过”，整体确认，未逐条回报）。清单如下（双击 `build/3.4.0-hover/start_replacer.cmd` 替换 Shion-dev；先从托盘退出诗音，用了聊天联动还要退出 Claude 桌面端）
  1. 替换器停下来等回车，最后显示“替换与校验已完成。”；启动后“关于”是 3.4.0，存档和设置还在。
  2. 启动后出现“重新连接”提示（老配置缺新事件；如果你改过 statusLine，则是只有“知道了”的说明），点一下后体检里 Claude Code 变 ✅。聊天联动不用重连。
  - 过程记录（2026-11-30，悬停修复版，装着的 exe 与新包一致、替换记录 complete）：
    - 已通过（用户逐项确认）：桌面端 Code 标签清单的悬停框完整（✓ ▶ ○ 5 行）；做完一项后数字和标题跟着变；开子代理悬停出现“子代理 ×1”，跑完后消失。
    - 日志与存档核对：任务标题 0 处；`subagent_start` / `subagent_stop` 都收到。子代理调用说明的前 20 字会作为“在做什么”记进日志（3.3.0 起就这样，隐私模式不记），不是任务标题。
    - 其余（终端 `claude` 的清单、第 1、2 条未单独回报的部分、第 6～11 条、暂停标签与检查点面板的悬停）：用户回复“其余都通过”。
    - **第 5 条通过**（过程：打开隐私模式后只剩数字、开着推进到 1/4 仍无标题，两步通过；关掉后用户一度报告“旧标题回来了”，排查和重测见下，最后用户确认当时看到的和重测一样）。
      - 已查：按同样顺序在测试环境复现（菜单开关、推进、关掉），内存标题全部清掉，关掉后只有 `#1`～`#4`，没复现出来（脚本只在临时目录）。日志时间线：隐私模式在 21:36:15～21:37:00 之间打开；清单整张下发（带标题）只有 21:36:15 那次，下一次是 21:39:18，晚于用户 21:39:00 的回报；日志和存档里演示任务标题 0 处。还不知道用户看到的具体是哪段文字、在哪里。
      - **受控重测通过**（21:43～21:45）：标记词清单只整张下发一次；开前悬停看得到四个词，开后全部消失（存档确认 True）；开着推进一项；关掉后（存档确认 False）四个词都没回来；日志和存档里 0 处。用户随后说第一次看到的“和这次一样”，即旧标题并没有回来；没有当时的截图。没有改代码。
  - 悬停：鼠标停在任务芯片上（此时用的是别的窗口），能弹出清单；暂停标签、检查点面板里被截断的会话名悬停也能看到。
  3. 让 Claude 建多项任务清单：芯片显示当前任务标题和 n/m，做完一项数字变化，悬停看到完整清单。**终端 `claude` 和桌面端 Code 标签各测一次**；桌面端留意清单有没有突然不显示。
  4. 开一个子代理：悬停出现“子代理 ×1”，结束后消失。
  5. 打开隐私模式：芯片只剩数字，悬停没有任务标题；关掉后旧标题不回来。
  6. 不建清单的普通对话：芯片和 3.3 一样。
  7. 关掉诗音再用 CC：任务正常创建和完成，没有卡顿或拦截。
  8. 体检面板：右键 → AI 连接 → 连接体检，各项和实际情况一致；点几次“重新检查”、切一次语言，面板不塌、不叠字。
  9. 移除连接 → 体检显示 ❌，点“连接”走完能修好（连接面板刚弹出时等一下再点）。
  10. 开机自启按钮：打开、关掉各一次，状态正确；快速双击不会开了又关。
  11. 日常用一阵，`shion.log` 里没有任务标题。

- [x] 3.3.1 真机验收（`build/3.3.1/start_replacer.cmd`）——2026-11-30 用户回复“验收通过”（整体确认，未逐条回报）
  - [x] 开着诗音和 Claude 桌面端（聊天联动已连接），在资源管理器里双击：中文提示完整、没有报错，并停下来等回车；按回车后看到“诗音本体”和“聊天联动”两行
  - [x] 停 30 秒以上：出现“已等待 …”进度行，列表没变化时不重复刷
  - [x] 右键托盘退出诗音：本体那行消失，“聊天联动”仍在
  - [x] 从托盘完全退出 Claude 桌面端（10 分钟内）：出现“诗音已全部退出，开始替换。”，最后“替换与校验已完成。”
  - [x] 启动 `Shion-dev`：“关于”是 3.3.1，存档和设置还在，Claude Code 与聊天联动不用重新连接
  - [x] 工作中把诗音移到屏幕左右两半能换边；两侧眨眼、捏脸、换表情正常
  - [x] 用一阵后 `shion.log` 里没有 `shion.v3.prewarm` 的 WARNING

- [x] 3.3.0 工作小动作真机验收（阶段 1 + 2）——2026-11-28 用户回复“验收通过”（整体确认，未逐条回报）。清单如下：
  1. “关于”里是 3.3.0；右键 → 设置里“工作时的小动作”默认勾选，切三种语言文案正常。
  2. 让 CC 连续跑工具：工具运行时低头专注；停下几秒后歪头一次并眨眼。
  3. 跑一个超过 20 秒的命令：嘴型变化并出现三个思考点。把诗音挪到屏幕左半边，气泡在左侧。
  4. 工具成功时偶尔眯眼笑加点头（长工具必定触发，30 秒冷却）；工具失败时受惊后缩，不晕头；1 分钟内再失败只换波浪嘴。
  5. 小动作进行中拖动、捏脸、敲头、摸头、拎起：立即停，松手后恢复；左右两侧的这些手势和眨眼没有变样。
  6. 在诗音面板上分别同意和否决一次授权：之后不冒多余的思考点。
  7. 活跃度调“安静”：只剩低头。
  8. 关掉开关：回到周期点头，失败时晕头并说“出错了”。重新打开后恢复；重启诗音后开关状态保持。
  9. 只有 ChatGPT（Codex）或 Claude 聊天在工作时，没有任何小动作。
  10. 连续工作 30 分钟以上出现一次哈欠。
  11. 日常用一阵，留意卡顿、内存明显变大或自行退出（本版没有做内存和帧率对比）。
- [ ] 3.2.0 额度预算阶段 3、4 合并验收。确认真实 CC 的会话预算与每日总计判断、Stop 后扫描及日志、并行会话在检查点分别停住和一起恢复或结束。检查标签悬停、Windows 托盘悬停和多屏定位。跨零点、批量超时和统计关闭已做隔离测试。
- [x] V2.1 第 2 步代码及合成预览（2026-11-03 用户确认通过，可本地提交，不 push）：statusLine 串联与恢复保护、体力隔离路径、四档替代图/三语台词、双击状态行、周报额度峰值行。
- [ ] V2.1 第 2 步真机动态观感：延后播报与复活跳跃、授权期间临时站起、双击状态行及不同 DPI；代码与合成预览验收不代替这些真实体验。
- [ ] V2.1 真实接入：先审阅实际 settings 差异再授权安装，确认已有 statusLine 输入/输出、冲突拒绝与断开恢复；本轮未改真实 settings。（2026-11-03 已在副本上 dry-run 出连接差异给用户审阅，见下方记录；尚未授权连接。）
- [x] V2.1 周报外观（2026-11-02 用户确认）：v3 三语卡片、日文比例字形、标签/数字基线对齐、价格右栏、柱图区分隔与首末日标注；按用户可选要求追加 Yu Gothic UI / Medium 字重，新快照 `build/weekly-ja-ui-medium-v4.png`，授权的小改已完成。真实窗口/导出仍按下项人工验收。
- [ ] V2.1 周报真机（2026-11-03 修复后）：窗口高度约为屏幕可用高度 85%、实时重绘清晰度、深色按钮观感、默认打开上周、窗口内上周/本周切换、窗口显示不抢焦点、主动点击后 Esc 关闭、不同 DPI/屏幕定位、保存 PNG / 复制粘贴观感、统计用量/署名开关。
- [ ] V2.1 周报真机：周一或之后首次启动的提醒，必须在问候与连接引导结束、无授权或输入面板时出现；点击查看上一周。本轮仅合成/隔离验证，未部署 Shion-dev、未重扫真实对话。
- [ ] V2.1 桌面 hook 两档体力：Code 标签页真实撞限额时是否触发 `StopFailure.error=rate_limit`，额度等待后自动继续时是否触发 `Notification.notification_type=quota_auto_resume_fired`；确认倒地/复活只改变待机，不影响授权、暂停、继续和中断。已通过合成路径和权限优先级测试，尚无桌面真实触发样本。

- [ ] 阶段 1：修复后桌面普通任务的完整生命周期、真实故障画面、活动中断连；原会话自动恢复或明确的恢复边界。
- [ ] 人工权限长等待、实际 PermissionRequest 语义；工具执行中 Interrupt 后工具进程及时终止。现有视觉“轮次 0、无异常”和官方 turn interrupted 不等于工具被及时终止。
- [ ] 两个现有项目真正并发、GUI 会话辨别（顺序 CLI 已通过，但短 ID 曾碰撞）；Claude/ChatGPT 并行隔离及桌面重连/观察开关的完整链路。
- [ ] 真实卸载/恢复、安装事务完整用户流程与长期附加延迟；62 次正常 Hook 样本不足以代表长期性能。
- [ ] 阶段 2：完整真实身份、前台任务绑定、可靠人工请求及 coverage；当前合成 GUI/Qt 截图不代替真实客户端、焦点、多屏或动态观感验收。
- [ ] 热修真机：诗音关闭时 hook 等待改善、运行时无回退、自定义端口分支；`find_cc_process` 和服务端协议进一步优化未做。
- [ ] v1 系列遗留：图标/README 媒体观感、ZIP 解压启动、干净无 Python Windows、杀毒表现；本任务不打包。
- [ ] v1 桌面交互：Win+D 恢复、置顶与附属面板避让、透明区点穿、不抢焦点、多屏/高 DPI、四档尺寸、动态动作及爱心/Z/睡眠观感。
- [ ] v1 Claude 实际联动：授权自动收起、暂停/继续、中断文字与工具分支、超时/静音、终端草稿与确认框保护、桌面复制“继续”、连接迁移不重复事件和登录自启。
- [ ] 三语菜单/台词/气泡、对话数字键与焦点、每日额度/时段问候/等级与存档迁移；逐项条件见归档，自动化通过不能替代用户观感。
- [ ] 菜单对齐与临时关闭联动（`feature/menu-parity`）：真机右键看两个子菜单的结构、截断与 tooltip；Claude 临时关闭后真实 CC 的授权框、停下中的 hook、反馈注入与重新开启的表现；离屏渲染和合成测试不代替真机。
- [x] Claude 临时关闭联动（2026-10-31 真机通过）：关闭时不弹面板、交回 CC 授权框；重新开启后授权面板同意/拒绝生效。
- [ ] 菜单标名（`feature/menu-claude-label`）：真机右键看顶层“Claude Code：…”状态行，以及“AI 连接 › Claude Code › / ChatGPT ›”两个子菜单的展开位置、宽度和 tooltip（高 DPI、多屏）；离屏渲染截图不代替真机观感。
- [x] ~~Codex 自动拉起（`feature/codex-autolaunch`）~~ **已取消（2026-10-31）**：功能已在 `feature/remove-codex-autolaunch` 删除，不再验收；Codex 用户改用“开机自启”。原因（Codex 的 KILL_ON_JOB_CLOSE Job）见下方记录和 spec.md 末节。
- [x] Codex 不再自动拉起（2026-10-31 真机通过）：诗音没开时新开 Codex 对话，诗音不出现，Codex 正常工作。
- [ ] Codex 窗口层级跟随（`feature/codex-autolaunch`）：关闭“置于最上层”后，Codex 桌面端窗口在前台时诗音浮在其上方且不抢焦点；在 Codex 里临时关闭 ChatGPT 联动或未安装联动时不再跟随；终端窗口（Windows Terminal 等）前台时不跟随；Claude 桌面端跟随不变；高 DPI/多屏观感。
- [x] Codex 桌面端窗口层级跟随（2026-10-31 真机通过）：未置顶时诗音浮在 Codex 窗口上方，其他程序照常遮挡。
- [ ] 单实例互斥锁（`feature/codex-autolaunch`）：多个 Claude 会话同时新开只剩一个诗音；Claude 临时关闭联动后新开 CC 会话不拉起诗音（源码版与打包版各验一次；原属上面已取消的条目，Claude 侧保留）；旧版诗音（无互斥锁）运行时新版不会重复启动；诗音被强制结束后能正常重新启动；退出后再启动正常。
- [x] 单实例互斥锁（2026-10-31 真机通过）：同时新开两个 CC 会话只出现一个诗音。
- [ ] 工作遥控按会话区分（`feature/per-session-remote`），日常试用时留意：只开一个 CC 会话时右键菜单和以前一样；开两个项目同时工作时，“停下 / 立即中断 / 做得好 / 有问题……”展开成子菜单，名称是项目文件夹名（同名带“(2)”，隐私模式显示“会话 1 / 会话 2”）；停下 A 时 B 继续干活；A 停住时暂停标签写“暂停中：A 的文件夹名”，在 A 的 CC 里说话只放开 A；两个都停住时出现检查点面板，可分别“继续 / 结束这一轮”，面板不抢焦点、出现后 0.6 秒内点击无效；“做得好 / 有问题……”只在选中的会话下一次工具调用时注入，选“全部”时每个会话各收到一份、好感度只加一次。
- [ ] 会话第一句话区分（`feature/session-labels`）：同一项目开两个 CC 会话并各说一句话，工作遥控子菜单显示“文件夹名 · 第一句话前 12 字…”；只开一个会话时仍只显示文件夹名；诗音启动前就开着、还没说话的会话显示原来的“(2)”编号；开隐私模式后显示“会话 1 / 会话 2”，关掉后不再出现之前的摘要；长名字被截断时鼠标悬停看到全文（高 DPI、多屏）；检查点面板的名字一致。
- [ ] 发布后日常使用中验证（按会话中断，原“发布前专门验收”）：两个会话都在跑长命令时只中断 A，A 的工具进程结束、B 的不受影响；选“全部”时两边都结束。

- 发布前安全修复（`feature/v2-security-fixes`，已部署 Shion-dev `b016547`）：
  - [x] 1. 启动后数据目录出现 `claude-link.json`，正常退出后消失（**隔离实例自动验证**，2026-11-01：打包版隔离实例 + WM_ENDSESSION 正常退出；真实 Shion-dev 启动后也确认文件存在）
  - [ ] 2. CC 里授权面板同意/拒绝、停下/继续、做得好/有问题照常（日常使用验收）
  - [ ] 3. 诗音没开时 CC 不卡、不弹面板（日常使用验收）
  - [x] 4. 诗音被强制结束、`claude-link.json` 留下后，hook 不采用旧令牌、交回 CC 自己处理（**隔离实例自动验证**，2026-11-01：强制结束隔离实例、伪造已不存在进程号的令牌两种情况，hook 均不发请求、占端口 socket 0 连接）；真实 CC 里“再启动诗音后联动恢复”的观感仍在日常使用中留意
  - [x] 5. 47613 被占时诗音不写 `claude-link.json`、日志有警告，hook 不给决定、不连占端口者（**隔离实例自动验证**，2026-11-01）
  - [ ] 6. ChatGPT 菜单“活动”几分钟后不再一直显示“待确认”（日常使用验收）
  - [ ] 7. 两个独立终端各一个 CC 会话，“立即中断”只选其一：只有被选的停下（日常使用验收）
  - [ ] 有条件时：用户目录经 junction 搬过家的机器上联动正常；令牌写不进去时诗音会说“联动凭据写不进数据目录……”（难以手动制造，可跳过）

- [ ] 删除朝向鼠标（`feature/remove-face`）：右键“动作”只剩跳一跳 / 去睡觉 / 趴一会儿（三语）；普通/活泼档待机时不再出现侧身，只有小跳和开心/发呆表情，表情明显多于小跳；旧存档正常加载。

## v1.1 待办
- [x] hook ↔ 服务端令牌认证 + `SO_EXCLUSIVEADDRUSE`（安全审查建议）：`feature/v2-security-fixes` 已实现、合并并部署 Shion-dev（2026-11-01），剩余真机项见验收清单
- [x] hook 耗时：诗音没开时的等待已在 v1.0.1 热修里去掉（见当前状态）。诗音运行时 PreToolUse 仍约 354 ms（源码）/ 435 ms（exe）：主要是进程启动，`find_cc_process` 只占约 26 ms；是否继续降另议
- [x] V2.1 第 0 步 statusLine 探测：桌面版不运行（现有/新会话均无记录），终端 rate_limits 在首条回复后出现；四档体力仅终端可用，桌面采用 hook 两档，真实触发见人工验收项。
- [ ] 接入 GPT / Codex
- [ ] 后续候选：Claude 桌面版聊天连接/断开前检测 Claude 桌面版是否在运行并提醒（v2.2.0 审查第 4 条，本次不做；目前只靠弹窗、README 和发布说明提示先完全退出 Claude）
- [ ] V2.1 候选：Codex 控制能力。实验结论：授权可行（异常时交回 Codex 自己处理，桌面端未测）；停下只能做到"检查点暂停 → 继续"；中断目前不可行。详见 docs/experiments/shion-v2-codex-control.md。

- [ ] **开关对用户开放之前**：缺身份、来源冲突或容量耗尽导致的全局 `ledger.uncertain` 也要加恢复条件或时效（审查遗留）。ChatGPT 菜单显示已在 `feature/v2-security-fixes` 加 600 秒时效（`TaskLedger.uncertain_at`）；调度器 `scheduler.py` 仍读粘滞标志，这一条仍未完成。
- [ ] ChatGPT 观察端凭据 `chatgpt-observer.json` 的读写仍走 `observer_files.reject_reparse`（检查所有上级目录）：用户目录在 junction 下时 ChatGPT 观察会报错。Claude 联动令牌已在 `feature/v2-security-fixes` 改为只查最后两层；观察端涉及 Codex 配置事务和 ACL 审查，未在该分支改动（范围外发现）。

## 最近几天的记录（摘要，完整原文见月度归档及专项报告）

- **2026-11-04 用发布提交 `ca9df3f` 重新打包并替换 Shion-dev**（证据在忽略目录 `build/v210-replacement-20261104/`，沿用 `v21-final-replacement-20261104` 的脚本，只改目录名、对比基准，并新增前置检查）：
  - **打包**：工作区干净，相对 `ca9df3f` 只差不进包的 `docs/progress.md`（打包不读 git、不含 docs），依赖版本一致，不生成 ZIP。新包 230 文件，exe `66a1bc8c…dfd78d890`。
  - **验证**：bundle_smoke **110 项通过**；观察端 stdio 烟测通过，响应与早上那次替换完全一致。
  - **替换**：替换器等用户退出诗音后原地替换，两次改名均一次成功。旧包（`1869f53` 版，exe `446ef22d…a17650a3`）230 文件逐个核对后保留为 `D:\desktop\tools\Shion-dev-before-2.1.0-20261104`，新目录 230 文件逐个核对一致。
  - **未变**：Codex / CC 配置哈希与任务开始时一致；存档 `v2_scheduler_enabled=false`、`claude_link_enabled=true`；`Shion-2.0.0` / `Shion-2.1.0` 两个 ZIP 未变。
  - 没有强制结束进程，未 push。

- **2026-11-04 只读探测：Claude 桌面版普通聊天有没有可用的开始/结束信号**：结论**没有**（只读，未改任何 Claude/系统配置；工具 `tools/probe_chat.py`，未提交；原始数据在被忽略的 `build/probe-chat-run1.jsonl` 和 `build/probe-chat-report-run1.md`）。
  - 记录范围：只存时间戳和元数据，不存对话、窗口标题原文、通知正文、日志行。
  - **第一轮**（前台一次 61 秒、最小化一次 84 秒，五种方法同时记录）：
    - UI Automation：无障碍树只有 37~50 个节点，像是窗口外框，没有聊天内容区；全程没出现过“停止/Stop”按钮。继续做需要给 Claude 加启动参数（如 `--force-renderer-accessibility`）或开系统屏幕阅读器标志，**不适合做成产品，已放弃**。
    - Shell Hook：没有任何任务栏闪烁（`HSHELL_FLASH`）；看到的“激活”事件是用户自己切窗口造成的，不是信号。
    - 窗口标题：长度全程不变。
    - 日志：`%LOCALAPPDATA%\Claude\logs\main.log` 等（不在 `%APPDATA%`）空闲时也持续写入，`start/complete` 等关键词的出现与开始/结束对不上，不可靠。
    - 通知：两轮都没有新的 Claude 通知。
  - **第二轮只重测通知**：通知访问授权已是允许；Claude 的“回复完成”开关本来就开着，用户检查过 Windows 勿扰和 Claude 的系统通知权限。通知中心里本来有 19~20 条来源是 Claude 桌面版的旧通知（只读应用 ID 和时间，不读正文），所以 Claude 确实会发通知；但不能确认它们来自聊天还是 Code 标签页。10:23~10:34 监听 11 分钟，用户在聊天里约 10:25 发了一个 3~5 分钟的长任务并最小化（中间切回来看过几次）：**没有任何新的 Claude 通知**。
  - **通知与 CC 活动的只读比对**（只用时间戳，不读内容；20 条 Claude 通知，时间范围 11-01 ~ 11-04）：
    - 按“每个会话最后一条 assistant 消息”比，±30 秒内对上 9 / 20。
    - 按“任意一条 assistant 消息”（含子代理文件）比，20 / 20 都在 11 秒内（多数 1~4 秒）；每条通知前后 5 分钟内都有 CC 对话记录写入（最少的两条为 7 条、12 条）。**20 / 20 与 CC 活动吻合，没有“非 CC 来源”，没有任何一条能归到普通聊天。**
    - 更正：口头汇报曾把“会话最后一条对不上”的数量说成 7 条，实际是 8 条（离会话末尾 22.9 分钟～3.4 小时）加 3 条（141/180/309 秒）；这 8 条在“任意 assistant 消息”口径下都在 1~2 秒内，对应会话中间某一轮的结束。
    - 证据强度：CC 活跃时 assistant 消息很密，“最近 1~2 秒”和“±5 分钟有记录”都容易满足，只能说明没有反例，不能证明每条都是回合结束。
  - **局限**：通知只测了一轮长任务，且用户中途切回窗口过几次；没测过“发完就一直最小化不看”的纯净情形。
  - **结论与影响**：外部信号（UIA/Shell Hook/通知/日志/标题）目前都不可用，**通知这条路关闭**（只会反映 Code 会话，不反映聊天）；普通聊天联动只走 V2.2 MCP 方案（见 spec「V2.2 Claude 桌面版聊天联动」）。
  - 工具备注：`tools/probe_chat.py` 有 `--only toast`（只开通知监听）、`--report`（对比表）、`build/probe-chat.stop`（让后台进程干净退出）；依赖 `uiautomation`、`pywin32`、`winrt-*` 只装在 `.venv`，没加进项目依赖。

- **2026-11-04 只读探测：CC 是否本地缓存额度信息（桌面版体力用）**：结论**没有**。
  - 范围：`~/.claude.json` 与 `~/.claude/`（排除 `projects/`，跳过名含 credential/token/secret/auth 的文件），1745 个文件；只记键路径和值类型，快照只存值哈希，不输出值。
  - 没有 `five_hour` / `seven_day` / `resets_at` / `utilization` / `rate_limit_status` 一类键。命中的只有静态项：`oauthAccount/organizationRateLimitTier`、`userRateLimitTier`、`hasExtraUsageEnabled`、`cachedExtraUsageDisabledReason`、`cachedGrowthBookFeatures/*usage*`、`pluginUsage`/`skillUsage` 的 `usageCount`、`projects/*/lastModelUsage`。
  - 在 Code 标签页发消息前后对比：值有变化的只有会话/备份/模型目录缓存的 mtime 和插件 `usage-rows-queued`，**没有任何额度类键更新**。
  - 结论：体力数据不能从本地缓存读；桌面版只能用 hook 两档 + 7 天额度最后已知值（终端 statusLine 的 rate_limits 已在第 0 步验证）；不按 token 推算额度。`lastModelUsage` 未展开看内容，若要用需单独评估。

- **2026-11-03 V2.1 周报第三轮修正**（用户验收真实数据预览通过，本地提交，不 push）：
  - **字体**：称号和总 TOKEN 大数字用真粗体（`card_font(..., hero=True)`：zh Microsoft YaHei Bold；en Segoe UI Bold，其余文字不变；ja 保持）。离屏渲染原先只加载 `msyh.ttc`，粗体没有真字库所以预览里偏细，`ensure_fonts()` 补加载本机已安装的 `msyhbd.ttc`、`segoeui.ttf`、`segoeuib.ttf`（只读系统字体，不复制不打包）。
  - **评语换行**：`wrap_lines` 改为两行均衡断行（`balanced_break`）：偏好两行等宽、上行略长、断在空格/全角标点后；不拆拉丁文本（英文只在空格处断）；末行至少 3 个非空字符；行首不出现 `，。！？…` 等。zh 示例得到“这周的 token 一口一口 / 全吃光啦，好能吃！”。纯宽度均衡会断成“一口一 / 口全…”，所以加了上行偏长的偏好。
  - **版面**：评语与“总 TOKEN”标签间距约 40px（标签 y 484→492）；本周未结束时隐藏“本周称号”标签。
  - **最拼的一天**：`peak_day` 改为在“已过去的日子 + 今天”中选（不含未来），卡片和高亮柱共用同一个值；周一只有今天有用量时为当天。
  - **英文**：标签统一全大写（`HARDEST DAY` 等）；估算说明 `Estimate only`，未计价为 `Estimate only · Some models not priced`；窄卡标签全大写，`APPROVED` 放不下被截成 `APPROV…`，改用 `ALLOWED`；第一排三张卡片等高有测试。
  - **两个偶发测试复核**（`test_permission::test_no_http_route_can_set_a_decision[extra5]`、`test_server::test_every_route_rejects_missing_or_wrong_token[token4-POST-/pause/wait]`）：上一轮全量里失败的错误类型都是 `ConnectionAbortedError: [WinError 10053]`（连接被中止，`socket.py` 读取处）。单独各重跑 3 次，共 6 次全部通过（日志 `build/flaky-*.log`）；之后全量（`build/weekly-fix-full3.log`）这两项也通过。判断为满载时的连接关闭类偶发，不是逻辑问题，未改代码。
  - **测试**：周报测试 80 项通过（新增字体、断行、40px 间距、最拼的一天一致、标签隐藏、英文大写与说明、首行等高）；全量 `1 failed, 2205 passed, 8 skipped`，唯一失败仍是 `test_make_media` 的跨盘 relpath（改动前同样失败，未处理）。
- **2026-11-03 V2.1 周报第二轮重排**（用户逐轮验收真实数据预览通过，本地提交，不 push）：
  - **称号**：`assets/weekly_titles.json` 八条评语（三语）和立绘按用户给的文案替换（quota→collapse、night→yawn、gold→cheer、approval/partner→done、hands_off→idle、treats→happy、quiet→slump），额度刺客日文名“枠キラー”；测试保证文案不含产品名。
  - **版面**（`shion/weekly_ui.py` 的 `paint_card` 重写，坐标仍以 1200×1500 为基准）：顶栏一行（左标题，日期 30px 以立绘轴线 x≈877 居中，跨年显示完整年份）；称号区“本周称号”标签 + 128px 粗体称号（过长自动缩字）+ 34px 评语最多两行（`QTextLayout` 断行）；立绘高 430（x 689～1066、y 225～655）加居中光晕；总 TOKEN 136px；3×2 圆角卡片格（输出 TOKEN / API 估价含卡内估算注 / 日均 TOKEN / 活跃天数 / 最晚活动 / 最拼的一天强调色边框）；诗音自身计数有记录时追加一行 6 张窄卡（新增紧凑标签 `weekly_chip_*`）；柱图占剩余高度，柱宽 118、顶部圆角，最高柱数字强调色加粗，不再单独写“最拼的一天”；底栏左项目链接（受开关控制）右“诗音 · Shion”。旧分隔线全部去掉。
  - **统计**：`report()` 增加 `active_days`、`days_elapsed`、`daily_avg`（总量 ÷ 已过天数，本周含今天）；用量关闭时这些不显示。
  - **台词**：新增 `weekly_title_label`、`weekly_active_days`、`weekly_daily_avg`、`weekly_latest_label`、`weekly_price_label`、`weekly_chip_*`；删除 `weekly_price`、`weekly_latest`、`weekly_no_stats`。
  - **测试**：周报测试 68 项通过（含逐语言“不溢出、不被省略号截断”、卡片格几何/颜色像素、立绘位置、最小字号 ≥28）。全量（`build/weekly-fix-full2.log`）`3 failed, 2191 passed, 8 skipped`：`test_make_media` 跨盘 relpath（改动前同样失败，未处理）；`test_permission`、`test_server` 各一项满载时偶发，单独重跑 190 项全通过。菜单指纹基准 `scheduler_disabled_a55825f.json` 已随上一轮更新。
  - **遗留**：内容最拥挤时（计数行 + 额度峰值行 + 未计价两行注）柱图只剩约 40px 高；真实数据未出现。日文估算注在卡内偶尔折出单字孤行。
- **2026-11-03 V2.1 周报真机验收问题修复**（用户验收通过，本地提交，不 push）：
  - **probe**：上周一至今触发“部分模型未计价”的模型名只有 `<synthetic>`（原先被 `model_name()` 归进 `<unknown>`）。
  - **显示**：`paint_card()` 以 1200×1500 为坐标基准；导出/复制仍画 1200×1500 位图，窗口用 `CardView` 在 `paintEvent` 里按实际尺寸缩放坐标直接重绘（不缩放位图）。窗口总高 = 屏幕可用高度 × 85%。卡片最小字号 28px（自动缩字下限也是 28，放不下省略）。底色 `#1A1212`，按钮深底橙边、选中橙底。“最拼的一天”标签框在首末日向内收以保持边距。
  - **逻辑**：菜单“诗音周报”改为单个动作，默认打开上周，窗口内“上周/本周”切换（`controller.switch_weekly`）。`report(..., today=)`：本周未结束（含周日当天）不评称号，显示“本周进行中 · 第 N 天”；今天之后画暗色虚框不标数字；最拼的一天只在今天之前的日子里选。摸鱼周规则改为 `usage_days ≤ 1`，`title_for` 里缺失字段视为不满足（用量统计关闭时不会误判）。诗音六项计数整周为 0 时换成一行“诗音这周还没记到数据～”。数字：≥1亿 两位小数、≥1000万 取整（英文 ≥1B 两位小数、≥10M 取整）。
  - **计价**：`<synthetic>` 原名保留；`estimate` 跳过 `<synthetic>` 和 token 全 0 的条目。用量缓存 version 1→2，首次启动会重扫一次。
  - **真实数据预览**（只在 `build/weekly-real-{prev,this}-{zh,en,ja}.png` 及窗口截图）：上周“吞金兽”2.95亿、本周进行中第 2 天；两周都不再提示未计价。真实存档 `weekly_stats` 为 0 天（已装 Shion-dev 尚未部署 V2.1 计数），所以显示空计数提示。预览用临时缓存只读重扫真实对话，未写真实 `usage.json`。
  - **测试**：周报与相关专项 174 项通过；全量 `2174 passed, 5 failed`（`build/weekly-fix-full.log`）。其中 3 项是菜单结构变化导致 `scheduler_disabled_a55825f.json` 菜单指纹过期，已只更新 21 个指纹值并通过；`test_hook` 耗时检查满载偶发，单独重跑通过；`test_make_media` 的跨盘 relpath 失败在改动前代码上同样失败，未处理。
  - **坑**：`test_menu_layout` 的 360 像素截断检查和 `test_weekly` 同进程跑时会差 1 像素（周报离屏加载字体影响菜单字体度量），改动前已存在，单独跑通过。

- **2026-11-03 V2.1 真实接入验收准备：替换 Shion-dev + 连接差异 dry-run**（证据在忽略目录 `build/v21-replacement-20261103/`；未连接、未改真实配置、未 push）：
  - **打包**：沿用 `security-replacement-20261101` 的 `build_no_zip.py`（调用 `tools/build.py` 的 `build_environment()`），从 `081111a` 构建，不生成 ZIP，依赖版本一致，226 文件，exe `ee5e6b9a…aeada60ba`。第 1 次 bundle_smoke 失败 `statusline-chains-original`：隔离环境 PATH 无 Git，原命令回落 PowerShell，冷启动超过原命令 1 秒上限，输出为空；隔离复现第 1 次空、之后正常（约 0.5 秒）。同一包重跑 bundle_smoke **110 项通过**（第 1 次结果留 `*-attempt1`）。观察端烟测通过、响应与上次一致。**遗留**：没有 Git Bash 的机器上，首次 statusLine 刷新可能丢掉原状态栏输出（时序边界，未改代码）。
  - **替换**：替换器等用户退出诗音后原地替换，两次改名均一次成功；旧包 220 文件逐个核对后保留为 `D:\desktop	ools\Shion-dev-before-v2.1-20261103`，新目录 226 文件逐个核对一致。Codex / CC 配置哈希与任务开始时一致，存档 `v2_scheduler_enabled=false`、`claude_link_enabled=true` 未变，`Shion-2.0.0-win64.zip` 未变，没有强制结束进程。旧 exe `b1c65811…278d6a`。坑：本会话每次工具调用都会触发 hook 短暂启动 `Shion-dev\Shion.exe`，替换器“连续无进程”检测会被干扰，等待期间不要调用工具。
  - **dry-run**：把真实 `settings.json` 复制到临时目录，模拟打包版菜单连接（`sys.frozen`、exe 指向 Shion-dev、root 为 `_internal`，Git Bash），只对副本执行 connect / disconnect；真实文件哈希不变、真实目录无新文件。当前状态 `stale`（缺 statusLine 记录）。语义变化只有两处：`statusLine` 由原 `python <home>/.claude/statusline.py` 换成 `Shion.exe --statusline --record <home>/.claude/settings.json.shion-statusline.json`（原值存记录文件并串联），新增 `StopFailure` hook；已有 8 个 hook 事件不变，其他键值不变但 `statusLine` 被挪到最前。真实连接还会产生 1 个 `settings.json.shion-backup-*` 和记录文件。副本上断开：statusLine 恢复原值，但会同时移除诗音全部 hook（断开语义），记录文件留下内容 `{}`。脱敏 diff 在 `dryrun/`。
  - **下一步**：用户审阅差异后决定是否授权真实连接。

- **2026-11-03 V2.1 第 3 步 体力正式图（用户验收通过，本地提交，不 push）**：
  - **素材**：`process_sprites.py --only yawn cheer slump collapse` 只新增这 4 张 448×512 图，其他 PNG 和 `fx_z.png` 不变。yawn、cheer 在 `STANDING`，slump、collapse 在 `SCALE_FROM_STANDING`。坑 1：yawn/cheer 进 `STANDING` 会让平均缩放比 0.8277→0.8239，使 sleep 重新生成与入库图不一致（`test_process_sheets` 失败）；新增 `AVG_EXCLUDE={yawn,cheer}` 让它们不参与平均，旧图可逐字节复现。坑 2：slump 横躺比画布宽（485>448），头居中会被裁；`EXTRA_SCALE["slump"]=0.90`，并在图宽≤画布时把整体夹进画布（对现有图无影响）。头大小只用数字与 idle 对比，没看原图。验收后 collapse 头偏小（宽约 277px vs 站立图约 295px），加 `EXTRA_SCALE["collapse"]=1.08` 并 `--only collapse` 重新生成（scale 0.439，尺寸 325×438），并排对比图 `build/s3-collapse-compare.png`。
  - **接入**：体力 1 档待机表情 yawn（替换 blink）、2 档 slump（替换 desk）、3 档 collapse（替换 sleep）；周报提醒用 cheer（`TEMP_STATES` 加 cheer，3 秒，不进菜单表情）。slump/collapse 与 desk/sleep 同样视为安静、不待机动作、不播时段台词；collapse 无 Z、不进 bed。授权面板弹出仍站起。同步 `bundle_smoke` 快照、spec 精灵表/体力表和测试。
  - **测试**：首次全量 `3 failed, 2159 passed, 8 skipped`（`build/step3-full.log`）；collapse 调整并修复坑 1 后再跑全量 `2 failed, 2160 passed, 8 skipped in 649.65s`（`build/step3-full2.log`），失败仅下面两项环境相关用例，不是全绿。失败项：`test_process_sheets` 首次失败已按坑 1 修复，第二次全量通过；`test_make_media` 在基线（stash 后）同样失败，原因是 pytest 临时目录在 C: 而仓库在 D:（`os.path.relpath` 跨盘），与本步无关；`test_find_cc_process…` 依赖本机是否有 claude 进程，基线单独复测通过，两次全量都失败，基线单独复测曾通过，原因未确认，疑似环境相关。
  - **下一步**：真机看动态观感、体力档位真实切换。

- **2026-11-03 V2.1 第 2 步 statusLine 与体力（代码及合成预览已获用户确认，本地提交，不 push）**：
  - **串联与配置**：标准库 `hooks/shion_statusline.py` / `--statusline` 读取 stdin，仅转发会话和两个窗口各两项数字，认证 POST `/usage/limits`，单次超时 0.3 秒；无效字段或不可达静默。原命令收到同一份原始输入，stdout 不做解码或修改，最多等待 1 秒，超时只保留已收到的原始输出。Windows 按官方规则用 Git Bash / PowerShell，兼容自定义 Bash 路径和 mingw64/bin，避免改成 cmd 语义；保留原 padding。安装记录与 settings 共用现有备份/原子替换事务，保留原 JSON 值字节，恢复只处理接管项；当前接管项、记录或任一事务依赖漂移时停止，回滚也不覆盖外部新内容。缺失活动记录时拒绝接管/断开，重复连接不写盘。
  - **额度与体力**：两个窗口独立校验有限非负数，允许超过 100%，过期/缺失隐藏。逐会话保存，展示有效观测最大值；statusLine 会话使用终端四档，不再被该会话的 hook 锁成两档。未知客户端的 `rate_limit` / `quota_auto_resume_fired` 仅设置/清除各自两档信号，不推断百分比、不看错误正文、不结算授权/暂停、不以普通消息复活。体力只在底层待机生效，工作/授权/暂停/拖动/手动表情/喂食优先；授权期间临时站起，播报等待空闲和气泡结束。终端去重用 v5 可选 `stamina_announced`，只存窗口时间和枚举，跨重启同档不重播。
  - **周报与文档**：只把本次收到且未过期的 seven_day 记入接收日期的峰值，保留 8 周；有值才显示额度行，参与“额度刺客”称号。不把旧会话的值重记到新日。同步三语文案、连接说明、README 和 spec；替代图沿用 blink/desk/sleep，没有制作新图或更改原始素材。
  - **测试**：首轮专项 510 通过、2 个新增测试把编号误当对象，修正后专项 80 通过；后补去重/记录冲突/存档/打包配置专项 `183 passed in 12.56s`。全量见总览：2147 通过、9 跳过，唯一旧测试失败已修正。最后专项 `369 passed, 1 skipped`，另有旧认证路由测试 WinError 10053（关闭未读完的 HTTP 连接）；该例及额度接口、旧安装提示、Bash/PowerShell 选择复核 `5 passed in 2.05s`，不宣称全量全绿。早一轮周报缓存原子替换曾出现 WinError 5，疑似文件被占用，原因未确认；随后该用例在 80 项中复核通过，未修改 usage 扫描实现。日志均在忽略目录 `build/stamina-*.log`。
  - **收尾验证**：PowerShell / Git Bash 最终专项 `85 passed in 9.88s`（`build/stamina-powershell-final.log`）；峰值未增加时不再反复推迟存档或重绘卡片，新增频繁更新回归，最新核心专项 `210 passed in 14.50s`（`build/stamina-complete.log`）。`check_private.py` 默认暂存区扫描通过；另外用同一检查器检查全部 28 个改动/新增文件，零命中（`build/stamina-worktree-private.txt`），`git diff --check` 通过。用户已确认代码与合成预览通过并授权本地提交（不 push）；提交前按 28 文件清单精确暂存并重跑暂存区隐私检查。
  - **打包验证**：仅在 `build/stamina-package/` 构建隔离测试包，未替换 dist 发行目录或已安装 Shion-dev。第一次直接调用打包器漏用 `tools.build.build_environment()`，包中混入不同的 ICU / UCRT 等 DLL，诊断见 QtCore 入口加载失败并表现为快照超时，具体故障 DLL 未单独定位；临时诊断脚本/包只在 build 中。按项目净化环境重打后整包冒烟 `102` 项通过（初次通过日志 `build/stamina-package-clean-check.log`，最终代码复核日志 `build/stamina-package-final-check.log` 同为 102 项），包括三语连接/恢复、快照、原状态栏串联、认证白名单和活实例事件。移除 Qt 的隔离副本也分别通过 PowerShell / Bash 的精确输入输出与认证元数据验证（`build/stamina-frozen-report.json`），最终再次验证两种 shell 均通过，普通冻结版快照重试 1.125 秒成功（`build/stamina-frozen-final.log`），确认 statusLine 无 Qt 依赖；源码模式同样有无 Qt 导入测试。最精简 PATH 找不到 PowerShell 的问题已改为系统绝对路径回退并复核。
  - **预览**：全为合成数据，终端四档 `build/stamina-step2-20261103-overview.png`；带 93% 峰值和对应称号的三语周报 `build/weekly-quota-step2-20261103-v2-{zh,en,ja}.png`，无数据隐藏由测试验证。新文件名避免旧图片缓存。真正桌面 hook 是否发出、窗口焦点/动态跳跃/高 DPI 仍待人工验收，未部署、未改真实配置。

- **2026-11-02 V2.1 第 1 步周报完成（用户已确认，可本地提交，不 push）**：
  - **范围**：新增 `usage.py`（标准库扫描/缓存/计价）、`usage_service.py`（单后台线程与取消）、`weekly.py`（纯数据计数/称号/周区间）、`weekly_ui.py`（QPainter 卡片/窗口）。接入状态存档 v5 可选字段、控制器现有事件与设置菜单、快照入口；打包清单补价格和称号 JSON。不增加依赖，不修改真实 settings、正式 hook 逻辑、体力或已安装 Shion-dev。
  - **用户补充已同步 spec**：每条消息 input + cache write + cache read 选档，按日期/明确模型版本/档位聚合；5m/1h cache write 分开累计（缺失全部按 5m）；渲染时乘当前单价，改单价无需重扫。`pricing.json` 仅采用官方页标准全局 API 数字，`as_of=2026-11-02`，用户已核对通过；Fast/Batch/地域/工具附加费不在估算范围。匹配仅允许明确版本和日期/latest 后缀；未知版本未计价，专测 `claude-opus-4-1` 不匹配。
  - **隐私与恢复**：只取白名单字段，消息去重键及缓存文件键分别用 sha256 / 前 16 位，不落明文路径/标识或内容；按本地日期保留 8 周，去重记录保留 8 天。较新有效流式 usage 用差额更新；截断、替换或过期去重键晚到时重建，未完成尾行不推进偏移；损坏缓存重建、失败不写部分结果，日志只记跳过条数。扫描只在后台，启动延迟 10 秒、Stop 后 30 秒合并触发及打开周报触发，关闭统计会取消扫描。
  - **统计**：任务/工作时长按会话记录（只算收到 Stop 的轮次，单轮 2 小时封顶，诗音中断的 Stop 不算完成），批准/拒绝只统计诗音实际生效决定，摸头和吃完零食沿用本机计数；不补造旧历史。最晚活动和夜猫子只使用 user/assistant 记录 timestamp，05:00 划活动日；额度无数据隐藏，不显示“未获取”。称号配置含 2 亿 token 阈值及八种三语称号。
  - **卡片与交互**：1200×1500，三语/大数单位，字体回退 Microsoft YaHei / Yu Gothic / Consolas；离屏 Qt 字体为空时只读取系统已安装字体，不复制/打包字体。终端色初稿经用户要求调整为背景 #1A1212、强调 #F4772E 等六种诗音配色；总/输出标签对齐，价格两行在右栏，唯一最高柱强调并标三语“最拼的一天”。窗口显示不激活，主动点击后 Esc 可关闭，保存与剪贴板自动测试使用假对话框/假剪贴板。现有立绘暂代，举报告新图仍属第 3 步。
  - **预览与提交状态**：诗音配色外观已获用户基本通过；本次五处修正已完成：日文 Yu Gothic 比例字形与零字距、柱图区上方分隔线及统一间距、最高日标注以柱子居中且根据边距缩小、总/输出 token 数字基线对齐、英文顶部 `> SHION / WEEKLY`。v3 三语快照 `build/weekly-layout-v3-{zh,en,ja}.png` 已离屏检查并获用户确认，用户明确允许本地 commit。价格已核对通过；全部快照、日志和临时 probe 仍在忽略的 build，不入库。
  - **日文字重小改**：按用户授权，日文优先 Yu Gothic UI / Yu Gothic，正文请求 Medium、标题 Bold，保留比例字形及零字距；离屏只加载系统已有 Medium/Bold 文件，不打包字体。新增快照 `build/weekly-ja-ui-medium-v4.png`；36 项测试通过（`build/weekly-ja-medium-verified.log`）。Yu Gothic UI 本身已有比例假名，测试检查自然假名宽度而非强制要求 palt 再次缩窄。
  - **v3 排版回归**：`tests/test_weekly.py` 36 项通过（`build/weekly-layout-v3-verified.log`），新增三语首日/末日最高柱的标注中心、完整文字缩放、卡片边距及唯一强调色测试；数字共用基线、英文标题、日文比例假名与零字距均有专测。此次只改周报渲染与规格/进度，未重跑产品全量；全量基线及 ZIP 偶发问题按下条保留。
  - **验证进展**：周报新增 28 项已通过（含用户指定 Opus 4.1 不匹配测试）；周报与状态机合跑 116 项通过；HTTP 复测通过。菜单/控制器/连接引导/调度显示/时段台词相关 230 项通过。第一次全量为 `50 failed, 2028 passed, 9 skipped, 2 warnings in 570.25s`（`build/weekly-full-tests.log`）；主要是新菜单位置使旧索引断言失效、周报先于连接引导播报及独立时段测试被新提醒影响，已调整位置/优先级及隔离测试；另两处 WinError 10053 均单独重跑通过。菜单基线只刷新 21 个菜单哈希，其他状态/计数/精灵字段逐项比对一致。第二次全量为 `1 failed, 2081 passed, 9 skipped, 2 warnings in 557.57s`（`build/weekly-full-final.log`）；唯一失败 `test_release.py::test_zip_contains_exact_bundle_and_licenses_with_stable_bytes` 在 ZIP 原子替换时 WinError 5 拒绝访问，记为“疑似文件被占用，原因未确认”。构建函数未修改，发布测试文件单独重跑 `4 passed in 1.50s`（`build/weekly-release-check.log`）；没有确认原因，不宣称全量全绿。本次运行中追加的空闲启动 8 周清理用例已随 116 项单独验证。两条警告为既有 Pillow getdata 弃用。

- **2026-11-02 V2.1 第 0 步可行性探测完成（本地提交，不 push）**：
  - **范围**：只新增标准库工具 `tools/probe_usage.py` 及隔离测试，未修改 `shion/`、正式 hooks 或安装器；真实 statusLine 经用户确认临时修改，现已按字节恢复。已有 spec/progress 规划改动按用户要求纳入本任务；三语 README 补上规划功能的平台限制，不表示功能已经实现。
  - **入库边界**：临时 statusLine probe 接收器/控制器及所有探测输出留在忽略目录 `build/`，不入库；`tools/probe_usage.py` 和 `tests/test_probe_usage.py` 按用户要求保留在 Git。此次只同步结论与规格，不修改产品代码或真实配置；提交前再次运行 `tools/check_private.py`。
  - **usage 结果**：真实只读扫描 199 个 jsonl；assistant usage 行 16,154，合格条目去重前 16,154、去重后 7,016；本地日期范围 2026-10-02～2026-11-02。最近 7 天四项逐日合计、模型名列表、客户端字段分布只写在忽略目录 `build/probe-usage.txt`，没有路径、项目名、对话内容或消息标识。`entrypoint` 分布：`claude-desktop` 35,728、`claude-vscode` 165、`cli` 861、`sdk-cli` 272；这是带该字段的顶层记录分布，不等于 usage 条目数，也不证明每条 usage 都能区分客户端。未知客户端值和不符合公开 Claude 模型名格式的值分别合并为 `<other>` / `<other-model>`，不回显自由文本。
  - **统计口径与局限**：完整扫描并按 `(message.id, requestId)` 去重，缺两种标识或日期/数值非法的条目不纳入；本次重复键保留首次遇到的有效记录。坏行及超过 1 MiB 的行在内存计数，不增加规格以外的报告项。第 1 步仍须明确流式重复记录的 usage 是否变化、应采用哪条；本探测不作为账单核验。按本机时区取本地日期，测试同时隔离 HOME / APPDATA / 配置目录，未运行产品全量测试。
  - **hook 调研**（官方文档核对；本机终端 CLI `2.1.289`）：[StopFailure](https://code.claude.com/docs/en/hooks#stopfailure) 的 `error == "rate_limit"` 是限流候选信号；[Notification](https://code.claude.com/docs/en/hooks#notification) 的 `quota_auto_resume_fired` 表示额度等待后自动继续，`quota_auto_resume_stale` / `quota_auto_resume_disabled` 不表示任务已经继续，这三种类型要求 2.1.234+。这些字段不能提供 five_hour/seven_day 百分比；rate_limit 也不保证是订阅窗口耗尽，自动继续不保证已用比例回到 50 以下。未新增真实 hook、未故意撞限额；桌面版支持和实际触发仍未验证，不能把文档信号当作真机验收通过。
  - **statusLine 实测**：已有第三方命令，临时接收器只投影顶层键名和额度数字，并串联原命令（1 秒超时）；未知键名合并为占位。用户在桌面版现有会话发两条并等回复：0 条记录；新开桌面版会话重试两条并等回复：仍为 0。终端版 rate_limits 在首条回复后出现；终端发两条并等回复：共 6 条调用记录，其中 4 条未带 rate_limits，后续 2 条带 `five_hour.used_percentage=9` / `resets_at=1793627400` 和 `seven_day.used_percentage=8` / `resets_at=1794186000`。调用次数不等于消息数；本次用户确认的结论为桌面版不运行 statusLine；版本变化后可重新验证。聚合元数据只在忽略目录 `build/probe-statusline.jsonl`。
  - **恢复核验**：原始备份 SHA-256 `88446db17715def1e3924ca0043a678567d025b2ac5d67eea6b497d6a5b130b5`；临时写入后 SHA-256 `e2706d60e3639e2f800c5df6bd9485a78a9af9ea5b8664a288bc56c78a9a1c51`。恢复前确认当前哈希等于临时写入后哈希，原子替换前再核对原字节未变；原始备份哈希通过后恢复，恢复后 SHA-256 与原始备份完全一致。无并发冲突。备份留在用户配置目录，文件名及阶段记录只在忽略目录 `build/probe-statusline-state.json`；接收器恢复后停止记录，防止会话缓存临时命令继续采样。隔离的安装/备份/并发修改拒绝恢复/原字节恢复测试均通过。
  - **结论与下一步（用户确认后更新）**：token 周报的数据源可行；桌面版不运行 statusLine，终端版 rate_limits 在首条回复后出现，临时配置已按哈希恢复。终端采用 statusLine 四档；桌面采用 `StopFailure.error=rate_limit` → 倒地、`Notification.notification_type=quota_auto_resume_fired` → 复活的 hook 两档，真实触发仍待人工验收。README 已注明四档仅终端可用；吞金兽阈值改为总 token ≥ 2 亿。第 1 步先做周报，体力和额度接入留在第 2 步。
  - **验证**：隔离 `tests/test_probe_usage.py` 6 项通过，覆盖跨文件重复、坏行/截断/超长行、非法标识/计数、时区、未知模型和客户端字段的隐私隔离、输入字节不变与固定输出位置。初次测试有一处期望数误写（把 user 行也算入 assistant 行），已修正；收尾重跑仍为 6 项通过。`tools/check_private.py` 暂存区检查与 `git diff --cached --check` 通过；真实聚合输出、临时接收器/控制器和状态记录均忽略、不入库。未运行产品全量测试。

- **2026-11-02 发布 v2.0.0**（证据在忽略目录 `build/release-2.0.0-check/`、`build/release-build-2.0.0-final.log`、`build/release-final-pytest.log`）：
  - **Codex 联动隔离测试**（`codex_isolated.py`，走菜单同一函数 `review_connection`，确认框自动点“是”，观察端命令指向打包版 `Shion.exe`；CODEX_HOME / HOME / USERPROFILE / APPDATA / SHION_DATA_DIR / SHION_INSTANCE_NAME / SHION_PORT 全部指向临时目录和空闲端口）：准备一份带注释、怪格式、末尾无换行、其他 MCP 和其他 hook 的 config.toml / hooks.json。两轮“安装 → 卸载”：安装后只有插入、原有字节逐字保留，MCP 只多 `shion_lifecycle_v1`，hook 多 7 组；按配置命令能启动打包版观察端；卸载后两个文件与原始字节完全一致，无残留。冲突 A（安装后改用户自己的行再卸载）：只移除诗音条目，用户修改保留。冲突 B（改诗音自己的条目再卸载）：拒绝卸载，文件不动。无残留进程，临时目录已删除。
  - **发现并修正的文案问题**：第一次跑时“备份文件存在”4 项不通过——Codex 安装本来就不另存配置副本（只在写入期间有事务记录，内容是哈希和插入位置），但三语菜单提示和 README 写了“写入前备份/保留备份”。用户选择改文案：提交 `0034dbb` 改为“只插入诗音条目、不另存配置副本、断开时按记录精确移除”，卸载提示改为“Codex 里的信任记录保留不动”；该检查项随之改为“只有 1 个所有权记录，且不含用户原文”，最终 **60/60 通过**。
  - **重新打包**：因菜单文案进了程序，从 `0034dbb` 重打；本地标签 `v2.0.0`（未推送过）挪到 `0034dbb`，标签对象 `9f7d867`，标签作者 noreply。zip **45,346,758 字节**，SHA-256 `7b2318fe79ed95cc3a27cf76cc14bd4b3bf2241dd8f6a1b49292bf83ebe08628`；bundle_smoke 99 项、观察端烟测、中文空格路径解压自检（99 项）均通过。上一版 zip（`9dde196a…`，基于 `db5b58a`）作废，挪到 `build/dist-archive-dev-20261102/`。全量 pytest `1 failed, 2049 passed, 8 skipped, 2 warnings in 603.39s (0:10:03)`，唯一失败仍是满载时的 `test_real_process_tree_is_terminated`。
  - **推送前审查**（40 个提交 + 标签）结果同下方记录：`check_private` 只有 `1f54cb6` 的已知虚构测试字面量；USERNAME / COMPUTERNAME 全文 0 命中；邮箱全部 noreply；无 >5 MB 文件，无 raw/build/dist/.venv。
  - **推送**：`git push origin master`、`git push origin v2.0.0` 两条命令。`git ls-remote origin`：`refs/heads/master` = `0034dbb04716…`，`refs/tags/v2.0.0` = `9f7d8677eda3…`（`^{}` = `0034dbb`），均与本地一致；与推送前相比只新增 `v2.0.0`，没有 feature 分支、`refs/codex/*`，没有推 backup。仓库 `iLLyaaaaaa/shion` Public、默认分支 master。
  - **Release**：中途发现本机 `gh` 凭据失效，由用户本人在本机重新登录后创建。`gh release create --verify-tag`，标题 “Shion 2.0.0”，Latest、非 Pre-release，发布时间 2026-11-02T00:16:35Z，正文与 `build/release-notes-2.0.0.md` 一致（只差末尾换行），附件 45,346,758 字节；从 Release 下载后 SHA-256 一致，公开下载地址返回 200。README 引用的 13 张图片/GIF 及 README、LICENSE 链接在 GitHub 上都返回 200，大小与本地一致。
  - **未做**：三项人工专测改为发布后日常使用中验证（见上）。

- **2026-11-02 合并 master、打包 v2.0.0、推送前审查**（只在本地，没有 push、没有创建 Release；证据在忽略目录 `build/release-2.0.0-check/`、`build/release-build-2.0.0.log`）。**注意：本条里的标签位置（`db5b58a`）和 zip（`9dde196a…`）已被上方发布记录取代。**
  - **合并与标签**：起点工作区干净、HEAD 为 `db5b58a`，`master`（`74121dc`，与 `origin/master` 一致）是其祖先；`git merge --ff-only` 快进到 `db5b58a`（38 个提交）。附注标签 `v2.0.0`（标签对象 `093f9c9`）打在发布提交 `db5b58a` 上，标签作者是 noreply 邮箱。**标签位置沿用 v1.0.0 的做法**：v1.0.0 标签指向发布内容提交 `7c34de6`，之后的“记录发布”文档提交（`3cc27ee`）排在标签之后；所以 v2.0.0 指向 `db5b58a`，本条进度记录是标签之后的单独提交，标签不移动。
  - **打包**：`tools/build.py` 从 `master` 正常构建，`dist/Shion` 220 文件 / 104.44 MB（99.6 MiB），bundle_smoke **99 项全部通过**；`dist/Shion-2.0.0-win64.zip` **45,346,513 字节**（222 个条目），SHA-256 `9dde196aeedf267e844053eb643217a8fdafd223a92921c89ad03e4a403a1107`（另用 `sha256sum` 复核一致）。构建前把 `dist` 里旧的开发版残留 `Shion-1.0.0-win64.zip`（46,695,060 字节，SHA-256 `7a1410dc…602ca9`）挪到 `build/dist-archive-dev-20261102/`，没有删除。
  - **烟测**：观察端 stdio 烟测（initialize / tools/list / ping / EOF 正常退出）通过，stderr 为空，响应与上一次替换逐项一致（`serverInfo.version` 仍是协议版本 `1.0.0`，有意保留）。解压自检：zip 解压到路径含中文和空格的临时目录，`testzip` 无错，根目录只有 `Shion/`、`LICENSE`、`assets/LICENSE`，解压出的 220 个文件与 `dist/Shion` 逐文件 SHA-256 一致，没有 `.venv`、`raw`、`build`、令牌或存档文件；对解压目录运行同一套 bundle_smoke 通过 99 项；临时目录已清理。这不等于干净机器验收。
  - **推送前审查**（范围 `origin/master..master`，38 个提交加本条记录）：每个提交运行 `check_private.py --ref`，37 个无命中，`1f54cb6` 命中 1 处（`tests/test_check_private.py` 里虚构用户名的测试字面量，同一文件在后续提交已改写，未改写历史，与 11-01 记录一致）；用 `USERNAME`、`COMPUTERNAME` 的值对完整补丁（含二进制，约 7.1 MB）、全部提交信息、标签和文件路径做不区分大小写全文匹配，均 0 命中；所有提交的作者与提交者邮箱都是 noreply 邮箱，提交信息里唯一的邮箱是 `noreply@anthropic.com`；范围内没有超过 5 MB 的文件（树内最大是 `hero.gif` 1.4 MB），没有 `assets/sprites/raw/`、`build/`、`dist/`、`.venv` 内容，没有音频/字体/字幕类文件，`git ls-files -ci --exclude-standard` 为空。
  - **待推送的引用**：`git push --dry-run origin master v2.0.0` 只显示 `74121dc..db5b58a master -> master`（快进，无需强推）和新标签 `v2.0.0`；`remote.origin.push` 未配置，不使用 `--all`/`--mirror`/`--tags`。本地存在的 `refs/codex/turn-diffs/*`、各 feature 分支、`v1.0.0` 都不会被推送；`backup` 远端不推。

- **2026-11-02 ChatGPT 未安装状态显示 + 原生风格菜单截图**（本地提交，没合并 master、没打包、没 push）：
  - **状态显示**：`ChatGPTConnection.activity()` 在临时关闭**或未安装**时返回“—”（`activity_link_none`），子菜单显示“活动：—”。`build_menu` 的 `status_row` 在 not_installed 时改用新增三语 key `menu_link_status_bare`（“{name}：{state}”），顶层只显示“ChatGPT：未安装”，原来的多行全文仍放在 tooltip。已安装、临时关闭、出错时的显示不变（新增三语×三状态参数化测试）。Claude 未连接时仍显示“未连接 · 空闲”，按用户决定没有改。`test_chatgpt_ui.py` 的辅助函数把连接视为已安装，因为它测的是“待确认”时效。基线 `scheduler_disabled_a55825f.json` 只刷新 `menu_sha256`：21 项中 18 项变化，12 个不同哈希一一对应；不变的 3 项是 ChatGPT 临时关闭阶段，其余字段逐项比对一致。
  - **截图**：`--platform windows` 时 Qt 已经使用 `windows11` 样式（圆角高亮、未勾选项没有方框），但 `QMenu.grab()` 只截客户区，真机上的圆角外框、细边框和阴影是 Windows DWM 加的，所以原图是方角。`render_menu.py` 在原生平台下照样补上外框（圆角 8 逻辑像素、1px 半透明边框、柔和阴影），offscreen 输出不变。`SESSION_SPECS` 改为按语言给虚构的第一句话，项目名都是 `my-app`。6 张图取 scale1.5，大小 48～61 KB，文件名不变。日文和英文的第一句话按程序规则截断到 12 个字。
  - **坑**：曾想把真实菜单弹到屏幕上再截屏来测外框，`grabWindow` 截到的是桌面壁纸（没有菜单），文件已立即删除，之后不再用截屏方式。外框参数按 Windows 11 规范模拟，需要真机对照确认。
  - **其他 README 媒体**：hero.gif（抽 4 帧）、pat、desk、permission 三语、sleep-bed 都只有桌宠和授权面板，没有菜单，不涉及旧菜单结构。
  - **验证**：全量 `--basetemp=.venv/preview-run/release-prep2`，结果 `1 failed, 2049 passed, 8 skipped, 2 warnings in 603.42s (0:10:03)`（日志 `build/release-prep2-pytest.log`）。唯一失败仍是满载时出现的 `test_real_process_tree_is_terminated`（见下方 11-01 记录），根因未确认。

- **2026-11-01 v2.0.0 发布准备**（只改版本号、文档、截图，没改功能代码；没合并 master、没打包、没 push）：
  - **版本号**：`shion/__init__.py` 改为 `2.0.0`。关于页、`QApplication` 版本、snapshot 标题、exe 版本资源（`tools/build.py` → `Shion.spec`）、ZIP 文件名都从这里读取。同步修改了测试里写死的地方（`test_release.py` 的 QApplication 版本、ZIP 名和 `fileVersionMS == 2 << 16`，以及 `test_windowing.py`），还有 spec.md 两处、三语 README 的下载文件名。`shion/codex_mcp.py` 里 `serverInfo.version "1.0.0"` 是 `shion_lifecycle_v1` 协议的版本，有意保留。
  - **README 三语**：结构不变，新增“ChatGPT（Codex）只读观察”“连接 ChatGPT（Codex）”“已知限制”三节。多会话选择、临时关闭联动、诗音没开时不拖慢 CC、Codex 窗口层级跟随写进功能；菜单路径改成“AI 连接 › Claude Code / ChatGPT › …”；隐私节补上一次性令牌与独占端口，以及第一句话摘要只在内存（隐私模式下不发送）。商标声明补上 OpenAI。
  - **截图**：原有 7 张用 `tools/make_media.py` 重新生成后像素完全一致（`permission.en.png` 只差 PNG 编码字节），没有替换。新增 6 张菜单截图 `docs/images/menu-ai.{zh,en,ja}.png`（AI 连接 › Claude Code）和 `menu-sessions.{lang}.png`（工作遥控 › 停下 › 按会话），由 `tools/render_menu.py` 渲染（scale 1.5，20～52 KB）。工具里的合成项目名改为虚构的 `my-app` / `notes`，第一句话改为虚构英文。菜单树 json 已检查，没有路径或用户名。
  - **发布说明**：`build/release-notes-2.0.0.md`（忽略目录、不入库），英中日三语。
  - **坑**：`rg 1\.0\.0` 搜不到 `test_release.py` 里以 `1 << 16` 写死的主版本号，第 1 次全量才暴露（日志 `build/release-prep-pytest-attempt1.log`）。修正后第 2、3 次全量都是 `1 failed, 2040 passed, 8 skipped, 2 warnings`（第 3 次 `in 607.48s (0:10:07)`，日志 `build/release-prep-pytest.log`；第 2 次 `-attempt2.log`），唯一失败是 `test_interrupt.py::test_real_process_tree_is_terminated`：`killed` 里只有 1 个 pid，没有直接子进程。单独跑这个测试 5/5 通过，整个 `test_interrupt.py` 3/3 通过（84 passed）；本次 `shion/` 只改了版本号字符串，没碰中断代码。推测是满载时的时序竞争：`.venv\Scripts\python.exe` 是转发器，子进程（转发器）在真正的 python 被结束后自己退出，`TerminateProcess` 就返回失败，曾孙进程也可能还没创建。**未修复、未确认根因**；这个用例对应发布前专测的“立即中断后工具进程是否结束”，专测时要实机确认。`make_media.py --output-dir` 指到 C 盘会因 `relpath` 跨盘报错，应输出到仓库内的 `build/`。

- **2026-11-01 合并安全修复、隔离验证并替换 Shion-dev**（证据在忽略目录 `build/security-replacement-20261101/`）：
  - **合并**：`git merge --ff-only feature/v2-security-fixes`，HEAD 由 `1500086` 快进到 `f8ec0a6`。worktree `..\shion-security-fixes` 扫描无 reparse point（junction 已在上一任务解除）、无未提交改动（只有被忽略的 `build/` 和缓存），用 `git worktree remove`（未加 `--force`）移除，分支保留；主仓库 `.venv` 与 `assets/sprites/raw`（23 项）完好。
  - **打包**：沿用 `build/session-labels-replacement-20261101/` 的脚本，只改目录名和备份名，不生成 ZIP。
    - 第 1 次：打包成功（220 文件），但 bundle_smoke 失败，`list index out of range`。原因是 `tools/bundle_smoke.py` 的 `MockHooks.link` 只写了 `{"token"}`，没有第二轮新增的 `pid` / `created`；打包版 hook 的 `read_link` 正确地拒绝了它、一个请求都没发，`mock.events` 为空。这是第二轮漏改的测试工具（当时只做了编译检查），不是产品代码问题。
    - 修正：`MockHooks.link` 改用正式的 `shion.loopback.write_token`，单独提交为 `b016547`（只改测试工具）。第 1 次的结果改名保留为 `*-attempt1`。
    - 第 2 次：从 `b016547` 完整重打，220 文件，bundle_smoke **99 项全部通过**（新增 `hook-sends-link-token`、`server-rejects-missing-token`），没有新 ZIP。观察端 stdio 烟测通过，响应与上次替换完全一致。依赖版本 PyInstaller 6.22.3 / pyinstaller-hooks-contrib 2026.9 / PySide6 6.12.0 / numpy 2.2.6，与 `requirements-build.txt` 一致。
  - **隔离验证**（`isolated_verify.py` → `isolated-verify.json`）：打包版在系统临时目录里运行，独立 HOME / APPDATA / CODEX_HOME / SHION_DATA_DIR、空闲端口、唯一实例名，ChatGPT 观察端预置为别的端口并关闭，存档预置 `permission_timeout=10`；隔离实例用原生 windows 平台（正常退出靠 WM_ENDSESSION，等同注销）。**a～d 全部通过**：
    - a. 启动后出现 `claude-link.json`，记录的写入者就是该实例；带令牌 `/health` 返回 200；`--hook PermissionRequest` 登记成功（日志有“有东西要你决定哦”），10 秒超时后撤回，不输出决定，退出码 0；WM_ENDSESSION 正常退出（退出码 0）后令牌文件被删。
    - b. 普通 socket 先占住端口：日志有“HTTP 服务启动失败”，没有令牌文件，实例仍在运行；`--hook PermissionRequest` 不输出决定，占端口 socket 0 连接。
    - c. 伪造进程号已不存在（句柄也已关闭）的令牌文件：PermissionRequest 和 UserPromptSubmit 都不发请求，0 连接；隔离实例被强制结束后令牌文件留下，`read_link` 拒绝，hook 不发请求，0 连接。
    - d. 不带令牌、错误令牌、300 字符畸形令牌请求 `/health`、`/event` 都返回 403。
    - 3 个隔离进程均已结束，4 个临时目录已删除，之后也没有 dist 下的 Shion 进程残留。
  - **替换**：开始时没有任何 Shion.exe 在运行，不需要用户关闭程序。替换器原地替换，两次改名均一次成功；旧包 220 文件逐个核对后保留为 `D:\desktop\tools\Shion-dev-before-security-20261101`，新目录 220 文件逐个核对一致。Codex / CC 配置哈希与任务开始时一致，存档 `v2_scheduler_enabled=false`、`claude_link_enabled=true` 未变，`Shion-1.0.0-win64.zip` 未变，没有强制结束进程。旧 exe `4834ed5a…55f458`，新 exe `b1c65811…278d6a`。
  - **用户启动新版后只读核对**：PID 5780 来自 `Shion-dev\Shion.exe`（exe 哈希与新包一致），同时监听 127.0.0.1:47613 和 47614；19:28:58 启动，19:29:01 真实数据目录出现 `claude-link.json`（只确认存在，没有读取或记录内容）。启动后日志 13 行，没有 WARNING/ERROR，没有端口被占或令牌写入失败；真实 CC hook 发来的 prompt / working / tool_done 都被新服务端接收（新 hook 带令牌和新服务端对上），prompt 行只有 `None` 和会话 ID，没有提示词内容。
  - 验收清单第 1、4、5 项注明“隔离实例自动验证”并打勾，第 2、3、6、7 项留待日常使用验收。未 push、未发布。

- **2026-11-01 安全修复第二轮**（同分支 `feature/v2-security-fixes`，在 `5164056` 之后新提交，不改写历史；本地提交、未合并、未 push）。来源是 reviewer 子代理对 `5164056` 的复审（结论“可以合并”）加我的独立复核。
  - **应修 1：旧令牌被信任。** 诗音被强制结束后令牌文件会留下；命名管道名是整台机器共用的，别的账户能在诗音没开时同时冒充管道和 47613，hook 就会带着旧令牌发出完整命令、采纳伪造的 allow。（子代理原判断只影响设了 `SHION_PORT` 的情况，复核后更正。）修法：令牌文件加 `pid` / `created`（写入者进程号、FILETIME 创建时间），hook 改用 `loopback.read_link`，只有写入者还在运行才采用令牌。新增 `winproc.process_running`，同一句柄上核对创建时间，并要求退出码是 `STILL_ACTIVE`。**踩坑**：最初只比创建时间，测试发现进程被 `kill()` + `wait()` 后，`Popen` 仍握着句柄，内核对象还在，`GetProcessTimes` 照样成功，旧令牌被当成有效。真实环境里任何握着诗音句柄的程序都会造成同样情况，所以加上退出码判断。Windows 上读不到自己的创建时间时，`write_token` 抛 OSError，按写失败处理。
  - **应修 2：junction 回退。** 令牌读写原来复用 `observer_files.reject_reparse`，会检查所有上级目录，用户目录在 junction 下时联动会悄悄失效。改为 `loopback` 自己读写，只检查数据目录本身和令牌文件本身；写入用同目录唯一临时文件 + `os.replace`，失败时删掉临时文件；读取限 4 KB。`start_linked` 改成返回 `ok` / `port_busy` / `token_failed`，`app.link_warning` 在 `token_failed` 时说新台词 `link_token_failed`（三语）。日志只记异常类型，不记路径。
  - **小问题**：hook 的 `request()` 收到 403 时重读令牌，令牌换了才用新令牌重试一次；`_Server.server_bind` 补设 `server_name` / `server_port`；所有选中会话都因共用进程没法结束时说新台词 `interrupt_shared_process`（三语）。
  - **新增测试**：
    - 写入者已退出（握着句柄的情况）、进程号复用两种情况下 `read_link` 拒绝，6 种缺字段或坏字段也拒绝；
    - 上级目录是 junction 时能读写；数据目录本身或令牌文件位置是 junction 时拒绝，且不往别处写；
    - 不留临时文件；`token_failed` 与三种提示文字；
    - 端到端：只靠 `start_linked` 写令牌，用 hook 真实的 `link_token` 读到并 `/health` 返回 200，退出后读不到；
    - 旧令牌 + 冒充者：2 种事件 × 2 种失效方式，hook 一个请求都不发；
    - 403 后令牌换了能重试成功，令牌没变时不重试、也不熔断；共用进程时的提示语。
  - **验证**：全量 pytest（PowerShell `$LASTEXITCODE`，worktree 内临时 junction，`PYTHONUTF8=1`）汇总原文：`2041 passed, 8 skipped, 2 warnings in 618.99s (0:10:18)`，退出码 0；两条警告都是既有的 Pillow `getdata()` 弃用提示。`tools/bundle_smoke.py` 仍未打包运行。
  - **范围外**：ChatGPT 观察端凭据仍会检查所有上级目录（已记入 v1.1 待办）。

- **2026-11-01 v2.0.0 发布前安全修复**（分支 `feature/v2-security-fixes`，从 `1500086` 派生，worktree `..\shion-security-fixes`，本地提交、未合并、未 push）。起因是同日的发布前审查（master `74121dc`..`1500086`，结论“修复后发布”，没有阻塞项）。
  - **令牌（应修 1、3）**：新模块 `shion/loopback.py`（只用标准库）。诗音每次启动生成 `secrets.token_hex(32)`；`server.start_linked` 先删旧的 `claude-link.json`，绑定 47613 成功后才写新令牌（复用 `observer_files.replace_private`，先清掉崩溃残留的暂存文件），端口被占时不写；`stop_linked` 退出时先删令牌再停服务。服务端 `_allowed()` 对所有路由（含 `/health`）核对 `Authorization: Bearer`（`hmac.compare_digest`），不对就 403、不读请求体。hook 读不到令牌就不发任何请求（按诗音没开处理），`probe_health` 重新读令牌。修复前，抢先占住 47613 的进程（包括别的 Windows 账户）能收到完整命令并回 allow，还能注入反馈、解除暂停；`/event` 等接口本机任何进程都能调。
  - **独占绑定**：47613 的 `_Server.server_bind` 和 47614 的 `_ExclusiveHTTPServer` 在 Windows 上设 `SO_EXCLUSIVEADDRUSE`，不设 `SO_REUSEADDR`（47614 原来用标准库默认，会设 `SO_REUSEADDR`）。
  - **ChatGPT 状态（应修 2）**：`TaskLedger.uncertain` 改成带 setter 的属性，并记录 `uncertain_at`，读取时仍是原来的粘滞布尔值（调度器不变）。`ChatGPTConnection` 的 `status()`/`activity()` 只看最近 600 秒（`UNKNOWN_WINDOW`）内的不确定/断开；`_unobserved_start` 只在启动后 `ledger.ttl` 内算；不开调度器时一次降级只断开一次，然后清标记。修复前 `_unobserved_start` 从不清除，菜单“活动”永远显示“待确认”，切换一次开关也会永久卡住。
  - **小问题**：`interrupt_work` 中，选中会话和没选中的工作会话报来同一个 CC 进程（pid + 创建时间）时不结束进程、改为只停下这个会话；hook 新增 `read_save_strict()`，存档读不到或损坏时不发 `prompt_head`。
  - **测试**：`tests/link_support.py` 加 conftest 的 autouse fixture：测试里起的 ShionServer 按端口登记令牌、写进当前 `SHION_DATA_DIR`，`run_hook` 在目标目录没有令牌时补上，hook 模块的令牌缓存每个测试清零。原来 13 个文件共 156 个用例因缺令牌失败，已全部改好。“连不上 / 不回包 / 熔断”这类用例改为先写一个令牌，保证仍真的去连。
  - **新增用例**：8 个路由 × 6 种错误令牌都返回 403；错令牌不转发事件、不取反馈、不能解除暂停；冒充者占着端口回 allow 时 hook 一个请求都不发（PermissionRequest / UserPromptSubmit / PostToolUse）；旧令牌被真服务端拒绝时不给决定；两个端口二次绑定失败；`start_linked` 写/删令牌、端口被占不写；真实 app 子进程不带令牌 403、第二个实例没有令牌文件；ChatGPT 五个时效用例；共用进程中断三个用例；prompt_head 在没有存档、存档损坏时不发。
  - **工具**：`bundle_smoke.py` 的 MockHooks 要求令牌，并新增 `hook-sends-link-token`、`server-rejects-missing-token` 两项；`benchmark_hooks.py` 写令牌。两者只做了编译检查，**没有打包、没有实际运行**。
  - **验证**：全量 pytest（worktree 内，临时 junction 指向主仓库 `.venv` 和 `assets/sprites/raw`，`PYTHONUTF8=1`）。
    - 第 1 次：`1 failed, 2022 passed, 8 skipped, 2 warnings in 623.91s`。唯一失败是 `test_permission.py::test_http_input_validation_and_limits` 发超大请求体时遇到 `ConnectionAbortedError [WinError 10053]`（服务端没读完请求体就回 400 并关连接），和调度审查报告里记过的同类偶发问题一样；单独连跑 15 次都通过。
    - 第 2 次：`2023 passed, 8 skipped, 2 warnings in 630.57s`，但测试全部通过后 Python 进程退出码是 `-1073740791`（0xC0000409，退出阶段崩溃）。
    - 第 3 次（`-X faulthandler`）：`2023 passed, 8 skipped, 2 warnings in 626.86s`，退出码 0，没有崩溃栈。
    - 第 4 次（和第 2 次同样的命令）：`2023 passed, 8 skipped, 2 warnings in 614.04s`，退出码 0。
    - 原代码 `1500086` 在临时 worktree 跑一次：`1955 passed, 8 skipped, 2 warnings in 604.41s`，退出码 0。
    - 退出阶段崩溃只出现过 1 次、没复现、原因未查明，**不能断定和本次改动无关**，后续全量留意。两条警告都是既有的 Pillow `getdata()` 弃用提示。
    - Git Bash 下记到的退出码 127 不可信（审查时原代码也是 127），本次改用 PowerShell 的 `$LASTEXITCODE`。
  - `tools/check_private.py` 检查暂存区通过，`git diff --cached --check` 通过。基线 worktree 已先单独解除 junction、扫描确认无 reparse point 后移除。

- **2026-11-01 合并 session-labels，替换 Shion-dev**：`git merge --ff-only feature/session-labels`，HEAD 由 `e5fee12` 快进到 `4ecaaaa`。worktree `..\shion-session-labels` 扫描无 reparse point（junction 已在上一任务解除）、无未提交改动（只有被忽略的 `build/` 和缓存），用 `git worktree remove`（未加 `--force`）移除，分支保留；主仓库 `.venv` 与 `assets/sprites/raw`（23 项）完好。打包沿用 `build/per-session-replacement-20261031/` 的脚本，只改目录名（证据在忽略目录 `build/session-labels-replacement-20261101/`）：依赖版本一致，不生成 ZIP，bundle_smoke 97 项通过，观察端 stdio 烟测与上次替换响应完全一致；新包 220 文件。替换器等用户退出旧诗音后原地替换，两次改名均一次成功，旧包 220 文件逐个核对后保留为 `D:\desktop\tools\Shion-dev-before-session-labels-20261101`，新目录 220 文件逐个核对一致；Codex/CC 配置哈希与任务开始时一致，存档 `v2_scheduler_enabled=false`、`claude_link_enabled=true` 未变，`Shion-1.0.0-win64.zip` 未变，没有强制结束进程。旧 exe `2c3f163b…81cd38`，新 exe `4834ed5a…55f458`。用户启动新版后只读核对：PID 365416 来自 `Shion-dev\Shion.exe`，同时监听 127.0.0.1:47613 和 47614，09:15:53 启动后日志 19 行、无 WARNING/ERROR；UserPromptSubmit 的日志行只有 `prompt None <会话 ID>`，没有提示词内容。未 push、未发布。

- **2026-11-01 同项目多会话用第一句话区分**（分支 `feature/session-labels`，从 `e5fee12` 派生，worktree `..\shion-session-labels`，本地提交、未合并、未 push）：原来 hook 的 UserPromptSubmit 不发提示词。现在 hook 新增 `prompt_head`（stdin 的 `prompt` 去掉 Cc/Cf 字符、压缩空白、最多 40 字），只在 UserPromptSubmit 且存档 `privacy_mode` 不是 true 时发送；服务端 `clean_prompt_head` 与 `clean_project` 同法清理，非字符串、为空或超过 40 字只忽略该字段（不 400）。控制器只对 `prompt` 事件把它交给 `SessionNames.note`，后者只记每个会话的第一句、截成 12 字 +“…”，存在内存字典里（随会话淘汰、`forget_all` 清除），隐私模式下不记录，打开隐私模式时 `forget_prompts()` 清掉已记的摘要。不写日志（控制器日志只有事件类型/detail/会话 ID，服务端只记请求路径）、不进存档。显示规则：文件夹只有一个会话 → 文件夹名；同文件夹多个 → “文件夹名 · 摘要”，摘要相同再加“(n)”，没有摘要的退回原来的“(n)”编号；隐私或无文件夹名仍是“会话 n”。工作遥控多会话子菜单的会话项按 240 逻辑像素截断、全文放 tooltip；检查点面板由 24 字截断改为同样 240 像素截断（`sessions.LABEL_W`）。`render_menu.py` 新增 `same_project` 场景（新场景在 `--baseline` 对照里跳过）。新测试 `tests/test_session_labels.py` 25 个。验证：全量 pytest（`--basetemp` 在 worktree 内 `build/pytest-tmp`）汇总原文：`10 failed, 1945 passed, 8 skipped, 2 warnings in 584.03s (0:09:44)`；10 个失败全在 `tests/test_process_sheets.py`，原因同前几次：新 worktree 缺 `assets/sprites/raw` junction，补上后单独重跑 `14 passed`。`render_menu.py --platform windows` 三语 `same_project` 子菜单已自查（显示“shion-pet · 把菜单截断的问题修一下，…”“shion-pet · Write the RE…”，不提交截图）。局限：摘要按字符截断，英文 12 字较短；同一会话第一句之后改名不跟随（按需求只记第一句）。

- **2026-10-31 合并 remove-face 与 per-session-remote，替换 Shion-dev**：`git merge --ff-only feature/remove-face`（`242b5bc`），再 `git merge --no-ff feature/per-session-remote`，合并提交 `7abd815`。唯一冲突在 `docs/progress.md`：两边在同样位置各加了状态、下一步和记录行，两边都保留；另外 `242b5bc` 把这个文件存成了 CRLF（`.gitattributes` 是 `* text=auto`），而且 remove-face 记录里的 `..\claude-pet-wt\remove-face` 中 `\r` 被写成了回车字符，合并时已恢复路径，并按 LF 存储。快照 `scheduler_disabled_a55825f.json` 没有冲突（per-session 没改它），合并后快照测试直接通过，`menu_sha256` 不需要重算，文件与 `242b5bc` 一致。全量 pytest（`--basetemp=.venv/preview-run/merge-per-session`）汇总原文：`1 failed, 1929 passed, 8 skipped, 6 warnings in 517.01s (0:08:37)`；唯一失败是已知的 `test_install_hooks.py::test_corrupt_json_not_touched`（GBK 解码），`PYTHONUTF8=1` 单独重跑 `1 passed`。两个 worktree（`remove-face`、`per-session-remote`）扫描无 reparse point、无未提交改动，用 `git worktree remove`（未加 `--force`）移除，分支保留，空的 `claude-pet-wt` 目录已删除。打包沿用 `build/lines-turn-replacement-20261031/` 的脚本（证据在忽略目录 `build/per-session-replacement-20261031/`）：不生成 ZIP，bundle_smoke 97 项通过，观察端 stdio 烟测与上次替换响应完全一致；新包 220 文件，比旧包少的正好是 8 张 `turn_*.png`。替换器等用户退出旧诗音后原地替换，两次改名均一次成功，旧包 228 文件逐个核对后保留为 `D:\desktop\tools\Shion-dev-before-per-session-20261031`，新目录 220 文件逐个核对一致；Codex/CC 配置哈希与任务开始时一致（Codex `config.toml` 相比上次替换后有变化，是本任务开始前就有的），存档 `v2_scheduler_enabled=false`、`claude_link_enabled=true` 未变，`Shion-1.0.0-win64.zip` 未变，没有强制结束进程。旧 exe `f852c131…75fb8d`，新 exe `2c3f163b…81cd38`。用户启动新版后只读核对：PID 342244 来自 `Shion-dev\Shion.exe`，同时监听 127.0.0.1:47613 和 47614，22:48:07 启动后日志事件正常、无 WARNING/ERROR。未 push、未发布。

- **2026-10-31 删除朝向鼠标（face）并停用 turn 帧**（分支 `feature/remove-face`，从 `5062919` 派生，worktree `..\claude-pet-wt\remove-face`，本地提交、未合并、未 push）：face 借用 turn_2 / turn_8 侧身，看起来仍像转身，一并删除。删去 `behavior.FACE_SECONDS`、`PetWindow.face()` 及只为它服务的 `_automatic_pose`（`idle_motion_active` 现只看自动跳跃）、controller 待机与菜单两处分支、三语 `action_face`、截图 `--face` 参数（现在传入会被 argparse 拒绝）；`SEQUENCE_GROUPS` / `EXACT_SEQUENCES` 去掉 turn，`assets/sprites/turn_1～8.png` 已删除，旧目录残留的 turn_*.png 会被忽略；`tools/process_sheets.py` 的 `SHEETS` / `EXPECTED` 去掉 `turn_sheet`（raw 里的 turn_sheet.png 保留不动，脚本不再读取也不再生成 turn 帧，`--only turn` 不再是合法选项；`process_sprites.py` 本就跳过 `*_sheet`）。待机动作 `IDLE_ACTIONS = ("jump", "expression")`，权重 1 : 2：自言自语可抽时 talk 10% / jump 30% / expression 60%（原 face/jump/expression 各 30%），冷却中 jump 33.3% / expression 66.7%（原各 33.3%）。存档从未有 face/turn 字段，新增测试确认带陌生字段的旧档照常加载。原来以 face 为载体的淡化/遮罩/中断测试改用跳跃或静止的捏脸松手姿势。`scheduler_disabled_a55825f.json` 只刷新 21 个 `menu_sha256`，其余字段逐项比对一致。验证：全量 pytest（`--basetemp=build\pytest-tmp-face`，在 worktree 内，`PYTHONUTF8=1`）汇总原文：`1877 passed, 8 skipped, 2 warnings in 517.70s (0:08:37)`，退出码 0；两条为既有 Pillow `getdata()` 弃用警告。截图 `--snapshot --jump --at .24` 正常。
- **2026-10-31 工作遥控按会话区分**（分支 `feature/per-session-remote`，从 `5062919` 派生，worktree `..\claude-pet-wt\per-session-remote`，本地提交、未合并、未 push）：hook 所有事件多带 `project`（只是 `cwd` 的文件夹名，不带完整路径），`/feedback/take` 也带 `session`；服务端 `clean_project` 去掉 Unicode Cc/Cf 字符和首尾空白，非字符串、含 `/` `\`、为空或超过 64 字时只丢掉这个字段，事件照常，旧格式事件不受影响。`RemoteHub` 新增按会话暂停、按会话放行（全局暂停中被单独放行的会话）和按会话的一次性“结束这一轮”代数；`wait_gate` 在全局或自己会话暂停时等待，不带会话的旧请求只看全局。UserPromptSubmit 只放开自己会话；为了单会话时与原来一致，放行某会话后如果没有别的会话单独停着或在等，就整个解除全局暂停；多会话选“全部”停下时会同时给每个会话单独打标记，所以 A 说话不会放掉 B。新文件 `shion/sessions.py` 负责菜单名称（首次出现顺序、同名 “(2)”、隐私或无名时“会话 n”）。菜单：0/1 个会话时走原代码路径，三语菜单树与 `5062919` 逐项一致；≥2 个时四个按钮变成子菜单（各会话 + “全部”），“继续”在多个目标时也是子菜单，“有问题……”选完会话再弹输入框。立即中断只结束选中会话的工具进程，收尾只解除这些会话的暂停。反馈队列项带可选 `session`，每个归属各最多 5 条；带 session 的取走“自己的 + 无归属的”，旧请求只取无归属的；“全部”给每个相关会话各放一份，好感度、表情、台词只算一次。检查点：1 个会话停住仍是暂停标签，文字为“暂停中：{名称}”；≥2 个停住时换成 `badge.CheckpointPanel`，每个会话一行“继续 / 结束这一轮”，不抢焦点、只响应鼠标、出现或会话集合变化后 0.6 秒才生效、键盘无效。新增三语 key：`pause_label_named`、`session_n`、`menu_all`、`checkpoint_title`、`checkpoint_resume`、`checkpoint_end`、`checkpoint_ended`。新测试 `tests/test_per_session_remote.py` 53 个。`render_menu.py` 增加 `one_session`、`two_sessions` 场景；基线快照 `scheduler_disabled_a55825f.json` 未改动（单会话菜单不变，快照测试直接通过）。验证：全量 pytest（`--basetemp=build\pytest-tmp\full`，在 worktree 内）汇总原文：`1 failed, 1951 passed, 8 skipped, 6 warnings in 494.08s (0:08:14)`；唯一失败是已知的 `tests/test_install_hooks.py::test_corrupt_json_not_touched`（子进程 stderr 按 GBK 解码失败），设 `PYTHONUTF8=1` 单独重跑 `1 passed`，与本次改动无关。三语单/双会话菜单截图和双会话停住的面板截图已自查（在忽略目录 `build/menu-shots/`、`build/checkpoint-shots/`，不提交）；面板最初因字体回退把标题裁掉一半，已改用台词字体并设最小行高。范围外发现（未实现）：单会话时没有“结束这一轮”的界面按钮（只有多会话面板有）；“继续（这一轮已结束）”只记最近一个会话；授权面板不显示项目名。
- **2026-10-31 删除 Codex 新开会话自动拉起**（分支 `feature/remove-codex-autolaunch`，从 `fad0e3a` 派生，worktree `..\claude-pet-wt\remove-codex-autolaunch`，本地提交、未合并、未 push）：诊断结论是 Codex 把 MCP 观察端放进 `KILL_ON_JOB_CLOSE` 且不允许脱离的 Job，观察端拉起的诗音会随 Codex 退出或关闭 MCP 一起被结束，所以决定不再由 Codex 拉起，Codex 用户改用“开机自启”。删除 `codex_mcp.py` 的 `autolaunch()`、`codex_link_enabled()`、`_AUTOLAUNCH`、`dispatch()` 中的调用及相关 import，`git diff d907e33 -- shion/codex_mcp.py` 为空（观察端转发、心跳、租约与 668962c 之前一致）；`launcher.py` 删除 `AutoLaunch`、`AUTOLAUNCH_COOLDOWN` 及不再用的 `logging`/`time`，保留 `shion_running()`、`launch_shion()`、`INSTANCE_NAME`；`tests/test_autolaunch.py` 删掉 Codex 观察端拉起的全部用例，Claude 拉起、公共函数、Claude 联动开关、单实例竞争用例保留；三语 README 常见问题各加一条“用 Codex 时诗音不会被自动拉起，建议右键 → 设置 → 开启开机自启”；spec.md 末节记录决定与原因。Claude hook 的 `claude_link_enabled` 判断、单实例互斥锁（`fad0e3a`）、Codex 窗口层级跟随（`4a6e9eb`）均未改动。验证：全量 pytest（`--basetemp=build/pytest-tmp4`，在 worktree 内）汇总原文：`1913 passed, 8 skipped, 2 warnings in 648.08s (0:10:48)`，退出码 0。首轮为 `11 failed, 1902 passed, 8 skipped, 6 warnings in 628.37s (0:10:28)`：其中 10 个是 `tests/test_process_sheets.py`，原因是新 worktree 没有 `assets/sprites/raw` junction（补上后通过）；另 1 个 `tests/test_install_hooks.py::test_corrupt_json_not_touched` 是子进程 stderr 按本机 GBK 解码失败，主仓库未改动的 `fad0e3a` 上同样失败，设 `PYTHONUTF8=1` 后通过，与本次改动无关。`tools/check_private.py` 暂存区通过，作者与提交者邮箱均为 noreply 邮箱。
- **2026-10-30 单实例改用命名互斥锁**（分支 `feature/codex-autolaunch`，本地提交、未合并、未 push）：`SingleInstance.acquire()` 在 Windows 上先 `CreateMutexW("Local\\" + 实例名)`（原子，实例名仍支持 `SHION_INSTANCE_NAME` 覆盖），返回 `ERROR_ALREADY_EXISTS` 就关掉本次句柄、照原样连一下已有实例的管道后返回 False；拿到锁的实例在整个生命周期内持有句柄，`release()` 才关闭，崩溃由系统回收。拿到锁后仍做原来的管道连接检查（兼容没有互斥锁的旧版诗音），再 `listen`，listen 失败会释放锁。命名管道服务保留，`launcher.shion_running()` 和 hook/观察端接口不变；非 Windows、创建锁失败时行为与原来一致。上一条的 xfail 竞态用例改为必须只剩一个：4 个进程对齐到同一时刻、一个测试里连跑 3 轮，另独立连续跑 5 次全部通过；另有 `tests/test_single_instance.py` 覆盖锁语义。
- **2026-10-30 Codex 桌面端窗口层级跟随**（分支 `feature/codex-autolaunch`，本地提交、未合并、未 push）：未开“置于最上层”时，`shion/foreground.py` 原来只在 `claude.exe` 前台时让诗音紧邻其上，Codex 桌面端窗口会盖住诗音。跟随目标改成常量集合 `CLAUDE_IMAGES={"claude.exe"}`、`CODEX_IMAGES={"chatgpt.exe"}`；Codex 只在控制器的 `_follow_codex_window()` 为真时才跟随（ChatGPT 联动 `connection_state()=="installed"`，即已安装且未临时关闭；关闭/未安装/读失败都不跟随，判断在每次前台事件时动态进行）。不加任何终端程序；重验、不激活、不绑定 owner、置顶时不跟随都不变，日志与注释改为中性说法。Codex 桌面端实际映像：已装包 `OpenAI.Codex_26.1027.3384.0_x64__2p2nqsd0c76g0`，主窗口（Chrome_WidgetWin_1，标题 ChatGPT）属于该包 `app\ChatGPT.exe`，只读枚举进程与可见窗口确认。局限：按映像名匹配，另一个同名 `ChatGPT.exe`（独立 ChatGPT 桌面应用）也会命中。
- **2026-10-30 Codex 新开会话自动拉起诗音（已于 2026-10-31 删除，见上方记录；`shion/launcher.py` 的公共函数和 Claude 侧改动保留）**（分支 `feature/codex-autolaunch`，从 `d907e33` 派生，worktree `..\claude-pet-wt\codex-autolaunch`，本地提交、未合并、未 push）：新增公共模块 `shion/launcher.py`（仅标准库）——`shion_running()`（命名管道检查，从 hook 挪来）、`launch_shion()`（DETACHED/NEW_PROCESS_GROUP/优先 BREAKAWAY、标准流 DEVNULL、`SHION_LAUNCHED_BY_HOOK`，只 Popen 不等待）、`AutoLaunch`（30 秒冷却，异常只记日志）和 `INSTANCE_NAME`（`shion/app.py` 改为从这里取）。Claude hook 改为薄包装调用它，行为不变；唯一新增：存档 `claude_link_enabled` 为 false 时 SessionStart 不拉起（读失败/缺字段按默认开启）。Codex 观察端 `dispatch()` 在转发 SessionStart 之后调用 `AutoLaunch.attempt`，管道返回 False 才拉（True/None 都不拉），任何异常只记日志、`observe_lifecycle` 返回不变；Codex 的“临时关闭”开关实际在 `chatgpt-observer.json` 的 `enabled`（不在 state.json），只有明确为 false 才不拉。conftest 新增 autouse 保护，所有测试都不能真的拉起诗音。**发现（已在后续提交修复，见下一条）**：Qt 6.12 在 Windows 上允许两个 `QLocalServer` 同时 listen 同名管道，`SingleInstance.acquire()` 先连后 listen，多个进程在同一毫秒内都通过“连接失败”检查时会同时成为赢家（实测 3～4 个对齐启动的进程全部 WON）；先后相隔几百毫秒则只有一个。另：刚拉起时那条 SessionStart 会丢（1 秒预算内不等 /health）。
- **2026-10-30 菜单连接管理对齐 + Claude 临时关闭联动**（分支 `feature/menu-parity`，worktree `..\claude-pet-menu-parity`）：两个子菜单统一为“连接：… / 活动：… / ─ / 连接 / 查看配置 / 临时关闭联动（重新开启联动）/ 断开并移除配置”，三语文案两边一致；顶层每个提供方一行“{名称}：{连接} · {活动}”，截断 240 挂 tooltip。Claude 新增临时关闭：`RemoteHub.set_link_enabled` 关闭授权队列（撤回全部请求，含已决定未取走的）、清暂停和中断并唤醒检查点等待；服务端 `/event` 忽略、`/pause/wait` 放行、`/permission/open` 不给 id、`/permission/wait` 一律 gone、`/feedback/take` 返回空且不取走队列；hook 脚本未改。开关存 `state.json` 的 `claude_link_enabled`，旧档默认开启。删除不再使用的 `menu_connect/menu_reconnect/menu_disconnect/menu_connection_status/chatgpt_install/disable/enable/uninstall`，`test_lines.py` 白名单缩小为 `connection_explain`、`menu_claude`。`scheduler_disabled_a55825f.json` 只刷新 21 个 `menu_sha256`，其余字段逐项比对一致。全量（`--basetemp=build\pytest-tmp\full2`）：`1870 passed, 8 skipped, 2 warnings in 607.21s (0:10:07)`，两条为既有 Pillow `getdata()` 弃用警告。第一次全量有 2 个失败：`test_menu_contents` 是旧断言没跟上，已改；`test_install_hooks.py::test_corrupt_json_not_touched` 是环境问题：当前会话设了 `PYTHONIOENCODING=utf-8`，子进程按 UTF-8 写 stderr，测试用 `text=True` 按 GBK 解码；去掉该变量后通过，与本改动无关。`render_menu.py --platform windows --baseline dc9fe3d` 三语无未挂 tooltip 的截断，ChatGPT 子菜单比旧版窄，英文 Claude 子菜单约宽 70 逻辑像素（“Disconnect and remove configuration”）。范围外发现：`ChatGPTConnection._unobserved_start` 从未被清除，所以 ChatGPT 活动总显示“待确认”；工作遥控置灰时好评/差评也无法入队（按要求整体置灰）。未合并、未打包、未部署、未 push。

- **2026-10-30 Codex 控制能力隔离实验**：仅临时 CODEX_HOME、临时项目、独立 CLI/TUI/app-server 和固定回环响应器，不改产品代码、真实 Codex/CC 配置或 Shion-dev。同步 Pre/Post 每次 125 秒等待可用；Pre deny 只挡当前调用，Post continue:false 的 stopped 状态仍未阻止下一工具。官方 turn/interrupt 可结束轮次，但两组测试父子工具进程八秒后仍运行。PermissionRequest allow/deny 有效；超时/崩溃回原审批，自动审批仍可能放行；事件输入无可靠人工等待标志且缺 tool_use_id/request_id。桌面独立实例隔离未证实，GUI 六项均未验证。详见 [控制实验报告](experiments/shion-v2-codex-control.md)，不开放 ChatGPT 控制能力；后续须先解决失败关闭、进程归属和桌面隔离。本地提交，不 push。
- **2026-10-30 `.venv` 事故恢复与替换收尾**：移除菜单 worktree 时漏解除指向主 `.venv` 的 junction，误删共享依赖；已单独解除链接、清理残留并重装运行、测试、构建依赖及 pip。本次 `pip check` 和全量 pytest 通过（汇总见上）；旧环境无完整版本清单，不保证所有开发依赖逐版本还原。`CLAUDE.md` 已加入 junction 单独解除及 worktree 移除前 reparse point 扫描规矩。替换状态 `complete`；只读核对新 exe 哈希与记录一致、47613/47614 均归新 Shion-dev（PID 30104）、08:39:40 最新启动以来日志正常、存档 `v2_scheduler_enabled=false`。证据在忽略目录 `build/menu-label-replacement-20261030/`；本次仅改规则与进度文档，本地提交、不 push。
- **2026-10-30 菜单给 Claude Code 标名**（分支 `feature/menu-claude-label`，`81b8361`）：顶层状态行改为“Claude Code：{状态}”；“AI 连接”拆成并列的“Claude Code ›”（禁用状态行 + 连接/重连/断开，tooltip 不变）和“ChatGPT ›”（原子菜单迁入，未启用 ChatGPT 时只剩前者）。新增 `menu_connection_status`、`menu_claude`、`menu_chatgpt` 三个 key，没有改 `connection_status`（双击状态气泡仍用）和 `chatgpt_manage`（ChatGPT 面板窗口标题），所以气泡和面板标题仍不出现 Claude。spec 品牌规则改为只有连接类标签可写“Claude Code”，`test_lines.py` 按新边界断言，其余文案仍不含 Claude。`scheduler_disabled_a55825f.json` 只刷新了 `menu_sha256`（菜单形状变了），其余字段未动。验证：全量 1820 passed、8 skipped、10 failed；10 个失败都在 `test_process_sheets.py`，原因是 worktree 缺被忽略的 `assets/sprites/raw/`，链接后 14 项全过，主仓库同样通过，不是本次改动造成；`render_menu.py --platform windows` 三语截图无截断或过宽（最宽为 en 路径失效状态行，约 450px）。未打包、未 push、未部署。
- **2026-10-29 文档整理**：8 份原未跟踪实验文档和 2 个脚本纳入本地版本管理；加上迁移的合并报告共 9 份文档。ACL 报告与探针标记废弃；先暂存扫描再脱敏。进度历史原文按月归档，首页改为当前交接摘要；没有修改产品代码、测试或实验脚本运行逻辑，没有打包、部署或 push。
- **2026-10-29 合并与审查**：热修和 V2 已合并；GUI 空档恢复审查修复已保留，最新验证及历史扫描限制见合并报告。早先热修 worktree 的失败记录留在归档，不覆盖本次合并全量结果。
- **2026-10-29 阶段 2**：租约与 P1～P5 核心、菜单及 GUI 隔离接入完成；真实能力缺口和默认关闭边界继续保留。
- **2026-10-29 阶段 1 续验**：工具离线放行、新会话恢复、单次 MCP 无响应后恢复、Interrupt 观察与视觉收尾有证据；进程及时终止、原会话自动恢复等仍未证明。新 41 次 Hook 与旧 21 次分组保留；两个现有项目仅顺序任务通过。
- **2026-10-28**：v3 真实安装和 PermissionRequest 修复部署；阶段 1 部分验收。事务/精简方案隔离验证通过；CLI 嵌套目录 ACL 阻断后根目录离线命令通过，未手工改 ACL。
- **2026-10-27**：全局观察 MVP 开发，后续已完成真实安装；公开历史用户名清理和隐私扫描工具落地，私有备份未清理。旧独立 ACL 方案已废弃，仅保留决策记录。

原条目核对（不计本页新增摘要）：原状态记录 58 条 + 历史小节 58 个 + v1.1 待办 4 条 = 120 条；归档保留 116 条，本页原样保留 4 条，合计 120 条，缺失 0。逐条原文及重复次数核对通过；包括嵌套清单在内的原列表项 780 条 → 780 条。归档原文加回本页原 v1.1 待办后，可逐字节重建整理前的 progress.md。人工明细的历史勾选状态未改写。
