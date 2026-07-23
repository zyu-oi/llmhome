# iot_sys_model 数据生成规则文档

> 用途：DLMS 设备集成 skill 第一步——生成 `iot_sys_model` 表的一条新记录。
> 本文档只定义**生成规则**（哪些字段问人、哪些字段自动算），实际的数据库连接、查重校验、写入操作由 Codex 在本地环境执行。
> 字段定义、枚举值等基础知识**不在本文档重复维护**，一律以 `references/DBKnowledgeBase.md` 为唯一权威来源，本文档只引用不复制。

---

## 一、字段清单

### 1.1 集成人员需提供（手工输入）

| 字段 | 类型 | 必填 | 说明 | 取值来源 |
|---|---|---|---|---|
| `manufacturer` | varchar(100) | ✅ | 厂家名称 | 自由文本，如 KAIFA、Holley、Landis |
| `model_code` | varchar(100) | ✅ | 型号代码，由集成人员自行指定 | 自由文本，建议格式见 3.2 |
| `device_type` | bigint | ✅ | 设备类型 | 从枚举中选择，枚举见 `DBKnowledgeBase.md`（第五节） |
| `device_sub_type` | bigint | ✅ | 设备子类型，默认 -1 | 从枚举中选择，枚举见 `DBKnowledgeBase.md`（第五节） |

> 以下为可选字段，非本次范围强制要求，但表中允许填写：`model_desc`、`model_name`、`active_class`（默认'1'）、`reactive_class`（默认'2'）、`meter_class`、`supply_voltage`、`communication_type`、`comm_module_type`、`diameter`、`flow_rate`、`module_type`、`picture`。集成时可以按需追问，不追问则留空/走默认值。

### 1.2 由脚本自动生成（无需集成人员提供）

| 字段 | 生成方式 |
|---|---|
| `model_id` | 查询 `SELECT MAX(model_id) FROM iot_sys_model`，取值 +1；若表为空则从 `10000` 开始 |
| `ptl_type` | 随机生成 8 位字符串（格式见 3.1），循环生成直到查库确认不重复 |
| `product_code` | 拼接 `{ptl_type}_{device_type}_{device_sub_type}`，如 `04010A02_1_10` |

---

## 二、唯一性校验规则

| 字段 | 校验方式 |
|---|---|
| `model_id` | 生成后建议 `SELECT 1 FROM iot_sys_model WHERE model_id = :val`，理论上 MAX+1（或首次的 10000）不会冲突，但并发场景下仍需校验，冲突则重新取 MAX+1 |
| `model_code` | 不做格式或唯一性强校验，由集成人员自行指定；写入前仍可查一次库仅用于提示（若已存在，提醒"该 model_code 已存在，是否确认覆盖/继续"，但不阻断流程） |
| `ptl_type` | 随机生成后循环查库：`SELECT 1 FROM iot_sys_model WHERE ptl_type = :val`，存在则重新生成，直到唯一 |

---

## 三、格式规则

### 3.1 ptl_type 生成格式

现网示例：`04010100`、`04010A02`、`04000A04`、`04110A04`、`05110A06`、`04130E01`

观察：8 位字符，字符集为**数字 0-9 + 大写字母 A-Z**（无业务含义，仅需格式一致 + 唯一）。

**规则确认**：首位固定为 `0`，其余 7 位不限制，从字符集中随机生成。

生成算法：
```
字符集 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
循环:
    ptl_type = "0" + 随机选取7位字符（从字符集中）
    查询数据库确认 ptl_type 不存在
    若不存在 -> 返回该值
    若存在 -> 重新生成
```

### 3.2 model_code 命名建议（非强制）

**现网实际上没有"厂商_型号"这类统一命名规范**——真实数据里 `model_code` 基本就是型号本身（如 `MA110`、`RU66L`、`dn100`、`6200s2`），很少带厂商前缀。所以不要建议集成人员按 `厂商_型号` 拼接，直接问"型号代码是什么"就行，参考格式给型号本身的例子（如 `MA110`），不要给 `KAIFA_SP01` 这种带厂商前缀的例子，容易误导。脚本不做格式或唯一性校验，用户输入什么就用什么。

---

## 四、交互流程建议

**核心原则：一次只问一个字段，优先用 Codex 原生的 `request_user_input` 工具**（渲染成可以上下键选、回车确认的选择器，不用打字）。

`request_user_input` 有硬性限制：每个问题最多 4 个选项、每次调用最多 4 个问题、每个问题除了给的选项外自带一个"其他"（用户可手打自由文本）。所以策略是：**能塞进 4 个选项的字段，全程用选择器；超过 4 个值的枚举，选择器只放最常见的几个 + 一个"其他"兜底项，选了"其他"再退化成文字列表手动挑。**

**步骤 1 — manufacturer：**

先查一次 `SELECT DISTINCT manufacturer, COUNT(*) FROM iot_sys_model GROUP BY manufacturer ORDER BY COUNT(*) DESC LIMIT 3`，取出现频率最高的 3 个厂家做成 `request_user_input` 选项，用户选中即可；数据库查不到或是全新厂家，走自带的"其他"手打厂家名。

**步骤 2 — model_code：**

纯自由文本，没有可选值可言，`request_user_input` 帮不上忙，直接用普通文字提示：
```
请输入型号代码（如 MA110）：
```
不校验格式，用户输入什么就用什么。

**步骤 3 — device_type（17 个值，超过选择器上限，走"常见值选择器 + 兜底列表"两段式）：**

第一步用 `request_user_input`，只放 DLMS 场景最常见的 3 个 + 兜底项：
```
选项：电表(1) / 水表(8) / 气表(9) / 其他类型
```
若选"其他类型"，再展示紧凑网格文字列表（不要用竖排 markdown 长表格，占屏幕），列出 `DBKnowledgeBase.md` 里剩下的全部值：
```
请选择设备类型（输入数字）：
 -1 不确定       0 区域          2 DCU/集中器    3 模块
  4 中继器        5 Gateway      6 Lorawan网关    7 采集器
 20 RTU设备      30 IHD         31 HUB          32 模组
 34 组播ID       88 前置机FEP    89 采集服务Core
```

**步骤 4 — device_sub_type（5 个值，刚好能拆成一个选择器 + 小兜底）：**

先用 `request_user_input`：
```
选项：未指定/默认(-1) / 单相表(10) / 三相表(11) / 其他子类型
```
若选"其他子类型"，文字列出剩下 2 个：
```
请选择设备子类型（输入数字）：
 12 三相三线直通表   14 CT三相表
```

**步骤 5-7 — 自动生成，无需用户输入：**
5. 自动生成 `model_id`（查 MAX+1）
6. 自动生成 `ptl_type`（随机 + 查重循环）
7. 自动拼接 `product_code`

**步骤 8 — 可选字段（先列清单，再用一次 `request_user_input` 处理跳过或输入）：**
```
以下字段可选，本次不需要可以全部跳过；如果要填写，也可以只填其中几个：
- model_name（型号名称）
- model_desc（详细说明）
- active_class（有功等级，默认 1）
- reactive_class（无功等级，默认 2）
- meter_class（计量等级）
- supply_voltage（供电电压）
- communication_type（通信类型，见 DBKnowledgeBase.md 枚举）
- comm_module_type（通信模块类型）
- diameter（口径，水表/气表相关）
- flow_rate（流量，水表/气表相关）
- module_type（模组类型）
- picture（图片地址）
```
列完清单后，立即用一次 `request_user_input`：
```
问题说明：不需要可选字段就选"全部跳过"；如果要填写，请用"其他"手打 `key=value`，多个字段用逗号分隔，例如 `model_name=xxx, model_desc=xxx, communication_type=6`。
选项：全部跳过
```
选"全部跳过"就直接进入步骤 9；用户通过"其他"手打内容时，直接解析这些 `key=value`，不要再额外追问"是否要输入"。输入示例：
```
model_name=xxx, model_desc=xxx, communication_type=6
```
> 这份清单要跟着第一节 1.1 的可选字段列表走，如果以后 `DBKnowledgeBase.md` 里 `iot_sys_model` 表新增/删减了字段，先更新第一节，这里自动跟着变，不要在这一步单独维护一份字段列表。
> 涉及枚举字段（如 `communication_type`）用户跳过或不确定时，不强行展开选择器，留空即可，别为了一个可选字段打断流程。

**步骤 9 — 汇总 + 生成 SQL，一次性确认（合并成一步，不要分两轮问）：**

把已收集/生成的全部字段列出来（枚举字段带中文说明，如 `device_type: 8（水表）`），**紧接着直接生成好 `INSERT` 语句一起展示**，不要先问一遍"信息对不对"、用户确认完再单独问一遍"要不要写入"——这是同一个决定的两个角度，合成一次问完：

```
[字段汇总表]

生成的 SQL：
DELETE FROM iot_sys_model WHERE model_id = ...;
INSERT INTO iot_sys_model (...) VALUES (...);
```

`request_user_input`（3 选项）：`执行写入` / `只保存不执行` / `需要修改`。选"需要修改"再回头问具体改哪个字段，改完重新走一次这一步（不用从头开始整个流程）。

选"执行写入"或"只保存不执行"，都按模式 A（见 `scripts/db_helpers.md` 第四节）处理：前者立即 `psql` 执行写入，后者只落盘不执行；两种情况都要把 SQL 存一份到 `output/iot_sys_model_<model_code>_<日期>.sql`。

---

## 五、枚举参考

**不在本文档中重复维护枚举值。** `device_type`、`device_sub_type` 的枚举定义以 `references/DBKnowledgeBase.md` 为唯一权威来源（该文件"通用枚举值参考 → 设备类型 / 设备子类型"章节）。

交互问答时，直接读取该文件对应章节，把枚举表格现取现用、展示给集成人员选择。若后续枚举有新增或调整，只需更新 `DBKnowledgeBase.md`，skill 无需同步改动。

---

## 六、SQL 模板

按 `db_helpers.md` 第四.1节要求：先 DELETE 再 INSERT，每条语句单行，主键是 `model_id`：

```sql
DELETE FROM iot_sys_model WHERE model_id = :model_id;
INSERT INTO iot_sys_model (model_id, manufacturer, model_code, device_type, ptl_type, device_sub_type, product_code, model_name, model_desc) VALUES (:model_id, :manufacturer, :model_code, :device_type, :ptl_type, :device_sub_type, :product_code, :model_name, :model_desc);
```

> 注意：`model_code` 不参与唯一性校验（第二节已约定），但 `model_id` 是自动生成的新值，理论上不会撞到已有行，这里的 DELETE 主要是为了让"重新生成同一个 model_code 对应的记录"这种场景也能重复执行而不报主键冲突——如果集成人员是要覆盖某个已存在的型号，应该直接告诉 Codex 目标 `model_id` 是多少，而不是走"自动生成"这条路径。

---

## 七、规则确认记录

| 问题 | 结论 |
|---|---|
| ptl_type 字符集/格式 | 首位固定 `0`，其余 7 位从 `0-9A-Z` 随机生成，无业务含义，仅需唯一 |
| model_id 起始值 | 首次从 `10000` 开始，之后按当前表中 `MAX(model_id) + 1` 递增 |
| model_code 是否校验 | 不校验格式、不校验唯一性，由集成人员自行指定 |
| 枚举/字段定义来源 | 统一以 `references/DBKnowledgeBase.md` 为准，skill 不重复维护，交互时现读现用 |
