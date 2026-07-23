# iot_ar_device 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 生成设备档案表 `iot_ar_device` 的数据。这张表是「导入测试库与配置校验」阶段的前置依赖：`scripts/check/iot_config_check.py` 支持用 `--device-no` 直接解析 `product_code`/`model_code`/`ptl_type`，需要先有一条设备档案。**本表只面向测试库，所有查重/自增/导入都使用 `config/database_test.env`，不要连接 `config/database.env` 标准库。**
> 字段定义、枚举值不在本文档重复维护，一律以 `references/DBKnowledgeBase.md` 第 1 节为唯一权威来源。

---

## 一、和之前几张表的关键区别

1. **这张表大量字段是"已经问过、直接复用"**——`model_code`/`product_code`/`device_type`/`device_sub_type` 来自 `iot_sys_model`，`protocol_type`/`fep_type`/`communication_mode` 如果做过 `iot_sys_model_config` 就直接复用那一步确认的值，不重新问。
2. **这张表的定位是"给测试校验用的设备档案"**，不是完整的生产档案字段全集，交互流程只聚焦让 `scripts/check/iot_config_check.py` 能正常解析目标设备需要的字段，其余生产环境才会用到的字段（比如 `cell_id`、`sap_id` 这类 DCU 子设备专属字段）按需询问，不强行展开。
3. **这一步只生成 SQL 到 `output/`，不在这里决定执行不执行**——导入统一在 `SKILL.md`「导入测试库与配置校验流程」阶段处理，目标库固定是 `config/database_test.env` 指向的测试库，不要在这一步自己往标准库写。

---

## 二、字段清单

主键：`device_id` | 唯一索引：`device_no`、`comm_device_no`

### 2.1 必须收集/生成

| 字段 | 来源 |
|---|---|
| `device_id` | 自动生成：直接使用 `config/database_test.env` 连接测试库，查 `SELECT COALESCE(MAX(device_id), 0) + 1 FROM iot_ar_device`；表为空则从 `1` 开始。如果连接失败，报错提示用户检查 `config/database_test.env` 配置。 |
| `device_no` | 问用户（自由文本，测试设备编号，必须唯一） |
| `comm_device_no` | 默认等于 `device_no`（`request_user_input` 2 选项："相同" / "不同，我要单独指定"，选不同才问具体值——只有子设备挂在DCU下这种场景才会不同） |
| `model_code` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `product_code` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `tenant_id` | 默认 `'123'`，问要不要改（一般不用改） |
| `protocol_type` | 复用 `iot_sys_model_config` 步骤已确认的值；如果那一步还没做，按同样的派生逻辑（见 `iot_sys_model_config.md` 第三节）临时问一次 |
| `fep_type` | 同上，复用/临时派生 |
| `communication_mode` | 同上，复用/临时派生 |
| `communication_type` | **单独询问用户确认**，默认建议 `6`（G3 PLC），但不能静默采用；枚举见 `DBKnowledgeBase.md`"通信类型" |
| `conn_type` | **单独询问用户确认**，默认值 `0` 可能导致 check/live 调用失败，不能静默采用；枚举见 `DBKnowledgeBase.md`"连接类型" |

### 2.2 有默认值，按需调整

| 字段 | 默认值 | 说明 |
|---|---|---|
| `device_type` / `device_sub_type` | 复用 `iot_sys_model` 已知值 | 不重新问 |
| `enable_status` | `1`（启用） | 默认启用 |
| `is_kms` | `0`（密钥存DB） | 默认不改 |
| `iot_device_type` | `1` | 默认不改 |
| `dev_status` | `0` | 默认初始状态，不主动推进注册流程 |
| `public_client_id` / `dcu_client_id` | 复用 `iot_sys_model_config` 里 `CLIENT.PUBLIC_CLIENT_DEFAULT`/`CLIENT.DCU_CLIENT_DEFAULT` 的值（如果配过） | 没配过就留空，不强行问 |

### 2.3 按场景才问，默认不展开

`device_ip`/`device_port`（仅 IP/TCP 类设备）、`area_id`/`full_area_id`（需要挂到具体区域时）、`cell_id`（GPRS设备）、`sap_id`/`master_device_no`/`master_device_type`（DCU子设备场景）、`is_fc_cache`/`is_sap_conn`/`is_dcu_package_conn`/`is_hand_shake`（和 `iot_sys_model_config` 里同名字段概念一致，默认 `0`）。这些一次性列出来，说明各自适用场景，然后用一次 `request_user_input` 提供 `全部跳过` 选项；如果用户要填写，直接使用工具自带的"其他"手打入口输入 `key=value`，多个字段用逗号分隔。选"全部跳过"就继续后续流程；用户手打内容时直接解析，不要再多问一轮。

---

## 三、交互流程

1. 问 `device_no`（唯一，必填）
2. `comm_device_no`：`request_user_input` 2 选项，默认"相同"
3. 自动复用 `model_code`/`product_code`/`device_type`/`device_sub_type`（来自 `iot_sys_model`）和 `protocol_type`/`fep_type`/`communication_mode`（来自 `iot_sys_model_config`，没做过就临时派生），汇总展示，问要不要调整
4. 自动生成 `device_id`：直接使用 `config/database_test.env` 连接测试库查询 `iot_ar_device`，不要使用 `config/database.env`。如果连接失败，报错提示用户检查配置文件。
5. **单独确认 `communication_type`**：这是通信模块大类，和 `communication_mode` 不是一回事，默认 `6` 可能不适合所有设备，不能静默使用。用 `request_user_input`：
   ```
   问题：请选择 iot_ar_device.communication_type（通信模块大类）
   选项：G3 PLC(6，默认建议) / TCP-IP(GPRS)(2) / HDLC-RS485(1) / 其他
   ```
   选"其他"时展示 `DBKnowledgeBase.md`"通信类型"完整枚举，让用户输入数字。
6. **单独确认 `conn_type`**：这是设备连接类型，默认 `0` 很可能无法支撑后续 check/live 调用，不能静默使用。用 `request_user_input`：
   ```
   问题：请选择 iot_ar_device.conn_type（连接类型）
   选项：TCP Server(1) / FEP长在线TCPServer(2) / 静态IP TCPClient(7) / 其他
   ```
   选"其他"时展示 `DBKnowledgeBase.md`"连接类型"完整枚举，让用户输入数字。只有用户明确选择默认时才使用 `0`。
7. 一次性列出 2.3 节的场景化字段，说明适用场景，然后用一次 `request_user_input` 提供 `全部跳过` 选项；需要配置时让用户直接通过"其他"手打 `key=value`
8. 汇总 + 生成 SQL 一起展示，一次性确认（`保存到output` / `需要修改`，这一步**不提供"执行写入"选项**，因为执行统一放到导入阶段处理）
9. 写入 `output/iot_ar_device_<device_no>_<日期>.sql`

---

## 四、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行，按 `device_no` 匹配：

```sql
DELETE FROM iot_ar_device WHERE device_no = 'YOUR_DEVICE_NO';
INSERT INTO iot_ar_device (device_id, device_no, comm_device_no, device_type, device_sub_type, model_code, product_code, tenant_id, protocol_type, fep_type, communication_mode, communication_type, conn_type, enable_status, is_kms, iot_device_type, dev_status) VALUES (1, 'YOUR_DEVICE_NO', 'YOUR_DEVICE_NO', 1, 10, 'MA110', 'PRODUCT_CODE', '123', 'DLMS', 0, 1, 6, 0, 1, 0, 1, 0);
```

---

## 五、规则确认记录

| 问题 | 结论 |
|---|---|
| 这张表的定位 | 给测试校验用的设备档案，不是生产完整字段全集 |
| 哪些字段复用已知值 | model_code/product_code/device_type/device_sub_type（来自iot_sys_model）、protocol_type/fep_type/communication_mode（来自iot_sys_model_config） |
| communication_type 怎么处理 | 单独用 `request_user_input` 询问，默认建议 `6`（G3 PLC）但不能静默采用；不在场景化可选字段里批量跳过 |
| conn_type 怎么处理 | 单独用 `request_user_input` 询问，默认 `0` 可能导致 check/live 调用失败，不能静默采用 |
| 是否在这一步决定执行写入 | 不决定，只生成到 `output/`，导入哪个库统一在「导入测试库与配置校验流程」阶段处理 |
| device_id 怎么生成 | 用 `config/database_test.env` 连接测试库查 `COALESCE(MAX(device_id), 0) + 1`，表为空从 `1` 开始；禁止去标准库查 |
