# iot_sys_ptl_profile / iot_sys_ptl_profile_detail / iot_sys_ptl_profile_event_code 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 生成曲线配置表 `iot_sys_ptl_profile`、曲线捕获对象表 `iot_sys_ptl_profile_detail`，以及事件曲线的事件码标识表 `iot_sys_ptl_profile_event_code`。三张表在同一个流程里连着生成，放在同一份文档里管理。
> 字段定义、枚举值不在本文档重复维护，一律以 `references/DBKnowledgeBase.md` 为唯一权威来源（第 6、7、8 节，以及"曲线类型"枚举）。

---

## 一、和 iot_sys_ptl_obis 的关键区别：没有固定厂家脚本

曲线/事件数据的描述格式**不固定**——可能是单独的表格文件，可能藏在 OBIS 表格的其他 sheet 页里，也可能完全没有单独说明。这种不确定性没法用一套固定的厂家 Python 脚本覆盖，所以这两张表**由 Codex 现场读取数据、现场解析**，不走 `scripts/obis_parsers/` 那种"选脚本执行"的路由模式。

---

## 二、字段来源

### 2.1 iot_sys_ptl_profile

| 字段 | 来源 |
|---|---|
| `product_code` | 复用 `iot_sys_model` 集成步骤已生成的值，不重新问 |
| `profile_id` | 拼接生成：`{model_code}#{product_code}#{obis}` |
| `obis` | 该曲线对象自身的 OBIS（解析自数据源，格式化规则同 `iot_sys_ptl_obis`：`-`/`:` 换成 `.`） |
| `profile_type` | 见第六节：先推断、后汇总确认 |
| `class_id` | 通常固定为 `7`（ProfileGeneric），除非数据源明确说明是别的 class |
| `index_id` | 该曲线对象对应的属性 ID，解析自数据源 |
| `create_time` | 生成时的当前时间 |
| `data_interval` / `unit` | 数据源里如果有周期说明（比如"15分钟"）才填，没有就留空，不瞎猜 |
| `need_create_task` | 默认 `'1'` |
| `profile_name` | 数据源里如果有曲线名称就填，没有留空 |
| `profile_sub_type` | 默认 `0`；**当 `profile_type = 3` 时是必填字段**（不能留默认不处理）：`0`=LP(负荷)，`1`=QP(质量)，按第六节关键词规则一起判定 |
| `func_type` | 数据源没有明确说明就留空，不强行猜是 103 还是 104 |

### 2.2 iot_sys_ptl_profile_detail

| 字段 | 来源 |
|---|---|
| `profile_id` | 同上，对应所属曲线 |
| `obis` / `class_id` / `index_id` | 该曲线**捕获对象**（不是曲线本身）的 OBIS/类ID/属性ID，解析自 capture_objects 列表（见第八节） |
| `sn` | 顺序号，按 capture_objects 列表里出现的先后顺序，从 1 开始递增 |

### 2.3 iot_sys_ptl_profile_event_code

| 字段 | 来源 |
|---|---|
| `ptl_type` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `register_code` | 事件曲线（`profile_type=4`）捕获对象里被判定为"事件码"的那一个，格式和 `iot_sys_ptl_obis.register_code` 一致（`class_id_obis_registertype_index`），见第七节判定逻辑 |

只有 `profile_type=4` 的曲线才会往这张表产出数据，非事件曲线不涉及。

---

## 三、曲线数据来源选择

**单独一次 `request_user_input`**（3 个选项，在限制范围内，不用兜底分级）：

```
这次要集成的曲线/事件数据，来源是：
1. 提供单独的曲线数据文件
2. 从已提供的 OBIS 表格里的其他 sheet 页解析
3. 都没有，直接从已解析的 OBIS 数据中的类 7 对象推断
```

---

## 四、三种来源的解析方式

### 4.1 来源 1：单独曲线数据文件

- 先按 `input/<manufacturer>/` 惯例扫描有没有明显是曲线说明的文件（文件名含"profile"/"curve"/"曲线"/"event"/"事件"关键词），扫不到再问用户要路径。
- 格式不固定，没法套用固定脚本。**由 Codex 现场读取文件内容**（Excel/CSV 均可能），自行辨认哪一列是 OBIS、哪一列是曲线名称/用途说明、哪一列是捕获对象列表、哪一列是周期/间隔，据此逐条抽取。
- 抽取完必须先汇总展示（见第六节），不能读完直接生成 SQL。

### 4.2 来源 2：OBIS 表格的其他 sheet 页

- 列出该 Excel 除 "Object Model1" 之外的全部 sheet 名。sheet 数 ≤4 时用 `request_user_input` 直接选；超过 4 个按 `iot_sys_model` 那套"常见几个 + 其他兜底"处理。
- 选中 sheet 后，同样是 Codex 现场读取、辨认列含义、抽取，逻辑同 4.1。

### 4.3 来源 3：从已解析的 OBIS 类 7 数据兜底推断

这种情况没有任何独立的曲线说明，只能从 OBIS 数据本身反推。**注意**：`iot_sys_ptl_obis` 这张表是模式 B（只生成到 `output/`，没有写库），所以这里不是去查库，而是要**回头重新读一遍当初生成 OBIS 数据时用的那份原始 Excel**（`input/<manufacturer>/` 下那份），只抓 `Class = 7` 的对象块：

1. 找出所有 `class_id = 7` 的对象，每个对象的 `obis` 就是候选曲线的 `obis`。
2. 每个对象的**属性 3（通常是 capture_objects）**，其原始 Excel 里的 `value_field` 一般也是 `{...}` 结构（和 `scaler_unit` 属性的解析方式类似），按逗号/分号拆开后，每一段应该对应一个被捕获对象的 `(class_id, obis, attribute_index)` 三元组，按出现顺序编 `sn`，作为 `iot_sys_ptl_profile_detail` 的行。
3. 这种来源下**没有任何业务命名线索**，`profile_type` 大概率推断不出来，第六节会体现为"无法判断，默认兜底值 + 标注 ⚠️"。

---

## 五、profile_id 拼接

```
profile_id = {model_code}#{product_code}#{obis}
```
`model_code`、`product_code` 复用 `iot_sys_model` 步骤已生成的值；`obis` 是该曲线自身的 OBIS（已格式化）。

---

## 六、profile_type 判定：先推断，最后汇总确认

**不逐条打断用户**，流程是：

1. 对每一条识别到的曲线，尝试从数据源本身找线索推断 `profile_type`：
   - 来源 1/2（有曲线名称/说明文字）：按下表**关键词优先级**匹配曲线名称（不区分大小写），**从上到下第一条命中就用，不再往下匹配**（比如名字同时含 "Quality" 和 "Event Log" 的，按 "Event Log" 规则判定为事件曲线，不要判成质量曲线）：

     | 优先级 | 名称关键词 | profile_type | profile_sub_type |
     |---|---|---|---|
     | 1 | 含 "Event Log" / "事件" | 4（事件曲线） | — |
     | 2 | 含 "Load Profile" / "负荷" | 3（负荷曲线） | 0（LP） |
     | 3 | 含 "Quality" | 3（负荷曲线） | 1（QP） |
     | 4 | 含 "Monthly" + "Billing" | 2（月结数据） | — |
     | 5 | 含 "Daily" + "Billing" | 1（日结数据） | — |
     | 6 | 含 "Display" / "Readout" | 0（其他非抄表任务） | — |
     | — | 都不命中 | ⚠️ 无法判断，默认 0，标注待确认 | — |

     `profile_type = 3` 时 `profile_sub_type` 是必填字段（不能只留默认值不处理），按上表 LP/QP 一起判定出来。
   - 来源 3（纯 OBIS 类7兜底）：没有名称可匹配，通常推断不出来，直接标 ⚠️。
2. **推断完，一次性汇总列出全部曲线**，附上推断依据，让用户确认/纠正，格式类似：
   ```
   识别到 N 条曲线，推断结果如下（⚠️ 表示不确定，需要你确认）：
   1. obis=1.0.99.1.0.255  → profile_type=3（负荷曲线）  依据：来源文件"曲线说明"列写着 "Load Profile"
   2. obis=0.0.99.98.0.255 → profile_type=4（事件曲线）  依据：OBIS 命名含 99.98（事件日志惯例）
   3. obis=1.0.0.1.1.255   → ⚠️ 无法判断，默认 profile_type=0（其他非抄表任务），来源仅为类7兜底推断
   ```
3. 用户可以指出要改的行（比如"第 3 条改成 3"），改完再继续生成 SQL。
4. 若某条 `profile_type = 3`，顺带把 `profile_sub_type`（0=LP负荷 / 1=QP质量）的判断也放进同一次汇总里一起确认，不再单独开一轮。

---

## 七、iot_sys_ptl_profile_event_code：识别事件曲线的"事件码"捕获对象

**只处理 `profile_type = 4`（事件曲线）的曲线**，其余曲线跳过这一步。

**关键认知（之前想岔了的地方）**：`capture_objects` 原始结构里每一项只有 `(class_id, obis, attribute_index, data_index)` 四元组，**没有名称**，名称在别的地方——每个被捕获的对象自己在 Excel 里也是独立的一个对象块（比如 `Event Object - Fraud Detection Event Log`，class=1，obis=`0-0:96.11.1.255`）。所以不能按 `capture_objects` 这一行本身的文字去匹配"Event Code"关键词（这个词根本不会出现在那里），得反过来：拿捕获对象的 `(class_id, obis)` 去 Excel 里查它自己的对象定义块，看这个对象本身是什么。

判定步骤：

1. 对每条事件曲线，取它 `capture_objects` 里的每一项 `(class_id, obis, attribute_index)`。
2. **先排除 Clock 类型**：`class_id = 8` 的基本都是时间戳（`Clock` 对象），事件曲线几乎必带一个时间戳捕获对象，但它不是事件码，直接排除。
3. 排除 Clock 后：
   - **剩 1 个** → 直接判定为事件码，不用往下走。
   - **剩 0 个** → 标 ⚠️，提示"这条事件曲线只捕获了时间戳，没找到额外的事件码候选，需要你确认"。
   - **剩 >1 个** → 先别急着问用户，按下面第 3.1 步再筛一轮，筛完还是拿不准才问。

   **3.1 多候选时的二次筛选**：对每个候选，回 Excel 查它自己的对象定义块（名称 + 各属性的数据类型），用两条线索排除掉不像事件码的：
   - **命名线索**：候选对象的名称如果和当前曲线名高度重合（比如曲线叫 "Debug Info Event Log"，候选对象名叫 "Event Object - Debug Info Event Log"），说明这就是曲线本身对应的事件值对象，优先保留；如果候选名称里带 "Text"/"Description"/"Detail"/"备注" 这类词，说明是补充说明文字，不是编码本身，优先排除。
   - **数据类型线索**：事件码本质是"码"，数据类型通常是 `enum` 或整数类（`unsigned`/`long-unsigned` 等）；如果某候选的数据类型是 `visible-string`/`octet-string`（文本类），基本可以排除——它更可能是事件描述文本而不是事件码。
   - 两条线索一起用：排除掉"文本类型"和"名称像补充说明"的候选后，如果**正好剩 1 个**，直接判定，不用问用户；如果筛完还是 **0 个或 >1 个**（说明剩下的候选没法用这两条线索区分开），才真正标 ⚠️，把每个候选的 `(class_id, obis)`、名称、数据类型都列出来，问用户选哪个。
4. 命中的那一项，按 `class_id_obis_registertype_index` 拼出 `register_code`（`register_type` 取 0，因为捕获的是属性不是方法）。
5. 判定结果并入第六节的汇总展示一起给用户看，不单独再开一轮确认。

---

## 八、执行方式：模式 B —— 只生成文件，不执行写入

和 `iot_sys_ptl_obis` 一致：这个库对这三张表存的也不是实际部署目标数据，生成的 SQL 只落盘到 `output/`，不执行 `psql -f`。

文件命名：`output/iot_sys_ptl_profile_<model_code>_<日期>.sql`（`iot_sys_ptl_profile`、`iot_sys_ptl_profile_detail`、`iot_sys_ptl_profile_event_code` 的语句写进同一个文件，按顺序：一条曲线的 profile 行 → 它的 detail 行 → 如果是事件曲线，紧接着写它的 event_code 行）。

---

## 九、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行。

```sql
DELETE FROM iot_sys_ptl_profile WHERE obis = 'xxx' AND product_code = 'yyy' AND profile_id = 'zzz';
INSERT INTO iot_sys_ptl_profile (product_code, profile_id, obis, profile_type, class_id, index_id, create_time, data_interval, unit, need_create_task, profile_name, profile_sub_type, func_type) VALUES ('yyy', 'zzz', 'xxx', 3, 7, 2, '2026-07-02 00:00:00', NULL, NULL, '1', NULL, 0, NULL);
DELETE FROM iot_sys_ptl_profile_detail WHERE class_id = 3 AND index_id = 2 AND obis = 'aaa' AND profile_id = 'zzz';
INSERT INTO iot_sys_ptl_profile_detail (profile_id, obis, class_id, index_id, sn) VALUES ('zzz', 'aaa', 3, 2, 1);
DELETE FROM iot_sys_ptl_profile_event_code WHERE ptl_type = '096B3LY8' AND register_code = '1_0.0.99.98.0.255_0_2';
INSERT INTO iot_sys_ptl_profile_event_code (ptl_type, register_code) VALUES ('096B3LY8', '1_0.0.99.98.0.255_0_2');
```

---

## 十、交互流程

1. 复用已知的 `model_code`、`product_code`、`ptl_type`（不重新问）
2. `request_user_input`：曲线数据来源三选一（第三节）
3. 按来源分支解析数据（第四节），Codex 现场读取、识别曲线和捕获对象列表
4. 汇总展示识别到的曲线 + `profile_type` 推断结果 + 事件曲线的事件码判定结果，请求确认/纠正（第六、七节合并展示）
5. 生成 `iot_sys_ptl_profile` + `iot_sys_ptl_profile_detail` + `iot_sys_ptl_profile_event_code` 的 SQL（DELETE+INSERT，单行）
6. 写入 `output/`，汇报统计信息（"识别到 N 条曲线，共 M 个捕获对象，其中 K 条事件曲线识别出事件码，已生成 xxx.sql"），不执行写库

---

## 十一、规则确认记录

| 问题 | 结论 |
|---|---|
| 是否走固定厂家脚本 | 不走，格式不固定，由 Codex 现场解析 |
| 曲线数据来源怎么定 | `request_user_input` 三选一：单独文件 / OBIS其他sheet / 兜底解析类7 |
| 兜底来源（类7）具体怎么解析 | 重新读原始 OBIS Excel，抓 class=7 对象的属性3（capture_objects）原始 value_field |
| profile_type 怎么确定 | 先按命名/说明关键词推断，最后一次性汇总给用户确认/纠正，不逐条打断 |
| event_code 怎么确定 | 只处理事件曲线，按捕获对象名称关键词匹配"事件码"，命中0个或多个时标注待确认，并入同一次汇总 |
| 是否执行写库 | 不执行，模式 B，只生成到 `output/` |
