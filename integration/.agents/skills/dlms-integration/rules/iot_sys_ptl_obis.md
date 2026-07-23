# iot_sys_ptl_obis 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 根据厂家提供的协议 Excel，解析生成 `iot_sys_ptl_obis` 表的 INSERT/DELETE 语句。
> 本文档只定义**生成规则**，实际的数据库连接、查重校验按 `scripts/db_helpers.md` 执行。
> 字段定义、枚举值等基础知识不在本文档重复维护，一律以 `references/DBKnowledgeBase.md` 为唯一权威来源（本表对应第 5 节）。

---

## 一、和 iot_sys_model 的关键区别

这张表**不是靠问答收集字段生成的**，而是"选对脚本 → 跑脚本解析 Excel → 出 SQL"。字段全部由脚本从 Excel 内容 + 数据库标准映射（`register_code → register_id / parse_data_type`）自动算出来，不需要向集成人员逐字段提问。

---

## 二、字段来源

| 字段 | 来源 |
|---|---|
| `ptl_type` | 复用 `iot_sys_model` 集成步骤已生成的值，通过 `PTL_TYPE` 环境变量传给脚本，**不重新问用户** |
| `obis` / `class_id` / `index_id` / `register_type` / `scalar` / `unit` / `rw` / `name` / `obis_name` | 脚本从 Excel「Object Model」sheet 逐行解析得出 |
| `register_code` | 脚本按 `{class_id}_{obis}_{register_type}_{index}` 拼接生成 |
| `register_id` / `parse_data_type` | 脚本连库查询 `iot_sys_ptl_obis` 现有标准映射（按 `register_code` 匹配），查不到则 `register_id` 退化为 `register_code` 本身，`parse_data_type` 留空 |
| `data_type_int` | 脚本按 Excel 里的数据类型字符串，对照内置 `TYPE_DICT` 映射成整数，查不到给 `-1` |
| `update_time` | 脚本生成时的当前时间 |

---

## 三、厂家脚本路由

`manufacturer` 已经在 `iot_sys_model` 集成步骤问过，这里直接复用，**不再问用户选厂家**。脚本只按厂家管理，路由以 `scripts/obis_parsers/routes.json` 的 `manufacturer -> 脚本列表` 为准：

1. 读取 `scripts/obis_parsers/routes.json`，找到当前 `manufacturer` 下的候选脚本。
2. 如果只有一个候选脚本，直接使用，并把"检测到厂家 XXX，使用 `obis_parsers/xxx.py` 解析"报给用户看（不用等用户确认，告知即可）。
3. 如果同一厂家有多个候选脚本，用 `request_user_input` 列出脚本名和 `description`，让用户选择要使用哪个脚本。不要根据 Excel 文件名、sheet 名或表头结构自动猜。
4. 如果 `manufacturer` 在 `routes.json` 里完全找不到对应脚本（新厂家、还没写解析脚本），提示用户"该厂家还没有解析脚本，需要先补充一份"，并可以参考现有 KAIFA 脚本协助编写。

---

## 四、输入 Excel 定位

1. 先扫描 `input/<manufacturer>/` 目录下最新的 `.xlsx` 文件（约定见 `input/README.md`）。
2. 扫描不到（目录不存在/为空），直接问用户要文件路径（自由文本，不是枚举，不用选择器）：
   ```
   未在 input/<manufacturer>/ 下找到 Excel 文件，请提供协议表格的完整路径：
   ```

---

## 五、执行方式：模式 B —— 只生成文件，不执行写入

**这张表不会写进 `config/database.env` 指向的库。** 这个库里的 `iot_sys_ptl_obis` 存的是标准参考数据（脚本查 `register_id`/`parse_data_type` 要用），不是这批新设备的目标库；生成的 INSERT/DELETE 语句是给项目实际部署的环境去执行的。

流程：
1. 设置通用环境变量（`PTL_TYPE`＝已知值，`INPUT_EXCEL`＝定位到的 Excel 路径，`OUTPUT_SQL`＝`output/iot_sys_ptl_obis_<manufacturer>_<model_code或ptl_type>_<日期>.sql`）。
2. 根据 `routes.json` 中选中脚本的 `required_env` 补齐脚本专属环境变量。KAIFA 当前两个脚本都需要 `INPUT_EXCEL`、`OUTPUT_SQL`、`PTL_TYPE`，标准映射统一从 `config/database.env` 指向的参考库查询。
3. 运行选中的脚本（如 `python scripts/obis_parsers/kaifa_leopard.py`）。
4. 脚本内部会连 `config/database.env` 指向的参考库做标准映射只读查询，这一步不用人工确认，只需要在汇报里说明采用了参考库映射。
5. 脚本跑完后，读一下生成的 SQL 文件，汇报统计信息给用户，比如：
   ```
   已生成 output/iot_sys_ptl_obis_KAIFA_MA110_20260702.sql
   共解析 N 个 DLMS 对象，生成 M 条 INSERT 语句。
   ```
6. **不执行** `psql -f`，到这一步就算完成，文件交给用户自行处理。

---

## 六、交互流程

1. 确认当前处理哪个 `ptl_type`/`manufacturer`（如果是刚做完 `iot_sys_model` 紧接着做，直接复用上下文里的值；如果是隔了一段时间单独触发，问一下"要为哪个已集成的 model 生成 OBIS 数据"，可以按 `model_code` 或 `ptl_type` 定位）。
2. 按第三节读取 `routes.json`，选择脚本：单脚本自动使用，多脚本用 `request_user_input` 让用户选择。
3. 按第四节定位 Excel 文件，报告定位到的文件路径（或走兜底询问）。
4. 运行脚本，生成 SQL。
5. 汇报统计信息 + 文件路径（第五节）。

---

## 七、写入模式

- [x] 模式 B：只生成 SQL 到 `output/`，不执行（这个库对 `iot_sys_ptl_obis` 存的是标准参考数据，不是目标库）

---

## 八、修改 register_id 时的注意事项

当校验工具提示 `capture` 或 `obis` 错误需要修改 `register_id` 时，注意以下陷阱：

### 陷阱 1：sed 替换范围过大

`register_id` 和 `register_code` 字段值可能相同（如都是 `1_0.0.96.11.14.255_0_2`），用 `sed 's/旧值/新值/g'` 会把两个字段一起改掉。**正确做法**：用 Python 脚本精确定位 INSERT VALUES 中第 6 个字段（`register_id`），只替换那一个位置，`register_code` 保持原值。

### 陷阱 2：DELETE 和 INSERT 必须成对处理

DELETE 语句用 `register_code` 匹配。如果标准库中已有该 `register_code` 对应的短码 `register_id` 记录，生成的 SQL 会新增一条长码记录但不会删除短码记录，导致重复。**正确做法**：如果标准库已有短码映射，直接从生成的 SQL 中移除该记录的 DELETE+INSERT，保留标准库原记录。DELETE 和 INSERT 要么一起保留、要么一起移除，不能只移除一半。

### 陷阱 3：禁止直接 UPDATE 测试库

当校验发现 unit/scalar/data_type 差异需要修正时，**禁止用 UPDATE SQL 直接修改测试库**。正确流程：
1. 先把差异逐条列给用户确认
2. 用户确认后，修改 `output/` 目录下的 SQL 文件（用 DELETE+INSERT 重新生成该条记录）
3. 重新导入 SQL 文件到测试库
4. 询问用户是否再次全量运行 check

### 修改后是否同步到标准库

当用户修改了 `register_id` 后（特别是给出了新的短码形式），**必须询问用户**：是否将这些修改同步到 `config/database.env` 指向的标准/参考库。标准库是以后生成和校验的基准，同步后其他设备集成时也能复用这些短码映射。用户确认后才按 `scripts/db_helpers.md` 的标准库写入流程执行。

---

## 九、规则确认记录

| 问题 | 结论 |
|---|---|
| 厂家路由方式 | 复用 `iot_sys_model` 已知的 `manufacturer`，不重新问；按 `scripts/obis_parsers/routes.json` 找到该厂家的脚本列表 |
| 同厂家多脚本时怎么选 | 不自动猜，直接用 `request_user_input` 让用户选择脚本 |
| Excel 输入定位 | 优先扫 `input/<manufacturer>/`，找不到才问路径 |
| 生成的 SQL 是否执行 | 不执行，只落盘到 `output/`（模式 B） |
| 标准映射查询方式 | 脚本内 `psycopg2` 直连只读查询，无需人工确认 |
