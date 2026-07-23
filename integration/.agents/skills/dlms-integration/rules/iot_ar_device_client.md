# iot_ar_device_client 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 为测试设备档案生成 `iot_ar_device_client` 客户端安全配置。它是「导入测试库与配置校验」阶段的前置依赖，依赖 `iot_ar_device.device_no` 已确定。
> 字段定义不在本文档重复维护，一律以 `references/DBKnowledgeBase.md` 第 2 节为唯一权威来源。
> **本表只面向测试库，所有查重/导入都使用 `config/database_test.env`，不要连接 `config/database.env` 标准库。**

---

## 一、定位与默认策略

这张表用于让测试库里按 `--device-no` 校验时能加载到 DLMS 客户端安全参数。测试场景默认配置一条 `client_id = 1` 的客户端即可满足基本校验和建档需要，不默认生成多客户端。

如果集成人员明确说要模拟生产多客户端（如 `1,16,2`），再按 `iot_sys_model_config` 的 `DEV_COMMUNICATION_SECURITY_PARAM` 模板扩展；否则保持单客户端，减少测试档案复杂度。

`general_signing` 控制是否在加密前对 APDU 做通用 ECDSA 签名：`0` 表示不签名、直接加密 APDU；`1` 表示先包装 `0xDF + 签名头 + APDU + ECDSA签名` 再加密。默认策略是**所有客户端都使用 `general_signing = 0`**，只有集成人员明确要求验证通用签名链路时才允许覆盖为 `1`。

加密客户端的 `security_policy` 默认统一使用 `108`（二进制 `0110 1100`）：按 DLMS Security setup version 1 的 bit 位解释，开启 bit2/3/5/6，即请求和响应都启用认证+加密；bit4/7 数字签名位不启用。不要把它误解为 `general_signing = 1`。

---

## 二、字段来源

主键：`(device_no, device_type, client_id)`

| 字段 | 来源 |
|---|---|
| `device_no` | 复用 `iot_ar_device` 步骤已确认的测试设备编号 |
| `device_type` | 复用 `iot_ar_device.device_type` / `iot_sys_model.device_type` |
| `client_id` | 默认 `1` |
| `client_name` | 默认 `'MC'` |
| `application_context_names` | 默认 `3` |
| `plaintext_security_control` | 默认 `3` |
| `security_policy` | 默认 `108` |
| `auth_id` | 默认 `5` |
| `security_suite` | 默认 `0` |
| `hls_password` | 默认 `NULL` |
| `global_unicast_ekey` / `global_broadcast_ekey` / `authentication_key` / `master_key` | 默认使用第三节的测试密钥模板 |
| `is_default` | 默认 `1` |
| `enable_invocation_counter` | 默认 `1` |
| `security_protection_type` | 默认 `2` |
| `general_signing` | 默认 `0` |
| `lls_password` 及所有 `*_id` 字段 | 默认 `NULL` |

---

## 三、默认 1 客户端模板

默认生成以下配置值。除 `device_no`、`device_type` 从上下文替换外，其余值直接使用：

| 字段 | 默认值 |
|---|---|
| `client_id` | `1` |
| `client_name` | `'MC'` |
| `application_context_names` | `3` |
| `plaintext_security_control` | `3` |
| `security_policy` | `108` |
| `auth_id` | `5` |
| `security_suite` | `0` |
| `global_unicast_ekey` | `'AZ7EYdW9d6ikqIHzJdpxnLvfKCd4zd9kuqlX4xiGSX/y1bu2xT9stC66BZrk1k1Y'` |
| `global_broadcast_ekey` | `'NXhLQNqYmlVUgOqEC0fQ16cq8i4NW2kppRD+QoD21XXy1bu2xT9stC66BZrk1k1Y'` |
| `authentication_key` | `'nRxmUlvJ0RusvTV5JvcEGcM6L6EXawS7LshZwnr8/Wby1bu2xT9stC66BZrk1k1Y'` |
| `master_key` | `'73yc8/qGKISh5uvo7vT50bQ32ejAFVznKCMvxXuqezby1bu2xT9stC66BZrk1k1Y'` |
| `is_default` | `1` |
| `enable_invocation_counter` | `1` |
| `security_protection_type` | `2` |
| `general_signing` | `0` |

> 这组密钥用于测试档案模板。若项目要求使用真实设备密钥、KMS ID 或不同安全策略，必须由用户明确提供覆盖值。
> `security_policy = 108` 表示请求/响应认证+加密；数字签名仍由 `general_signing` 控制，默认保持 `0`。

---

## 四、交互流程

**即使全部字段都用默认值，也绝不能静默生成 SQL。** 这张表字段虽少，但安全密钥和 `security_policy` 一旦配错会导致后续 check/live 调用失败，必须先展示完整配置摘要、等用户确认后再写 `output/`。

1. 复用 `iot_ar_device` 已确认的 `device_no`、`device_type`，不要重新问。
2. **先展示完整配置摘要表**（不要只列 5 个字段），至少包含第三节默认模板里的全部非 NULL 字段及其实际值。推荐格式：

   | 字段 | 值 |
   |---|---|
   | `device_no` | （来自上下文） |
   | `device_type` | （来自上下文） |
   | `client_id` | `1` |
   | `client_name` | `MC` |
   | `application_context_names` | `3` |
   | `plaintext_security_control` | `3` |
   | `security_policy` | `108`（请求/响应认证+加密，不含数字签名） |
   | `auth_id` | `5` |
   | `security_suite` | `0` |
   | `global_unicast_ekey` | （完整测试密钥，不要省略） |
   | `global_broadcast_ekey` | （完整测试密钥，不要省略） |
   | `authentication_key` | （完整测试密钥，不要省略） |
   | `master_key` | （完整测试密钥，不要省略） |
   | `is_default` | `1` |
   | `enable_invocation_counter` | `1` |
   | `security_protection_type` | `2` |
   | `general_signing` | `0` |

   摘要展示完后，**必须立刻**用 `request_user_input` 确认（不要假设用户会接受默认）：
   ```
   选项：使用默认1客户端配置 / 需要修改 / 取消生成
   ```
3. 选"使用默认1客户端配置"：才生成 SQL 到 `output/iot_ar_device_client_<device_no>_<日期>.sql`，不直接执行。
4. 选"需要修改"：让用户通过 `request_user_input` 的"其他"手打 `key=value`（多个字段逗号分隔）一次性覆盖；修改后重新展示完整摘要表，再次 `request_user_input` 确认。
5. 选"取消生成"：停止，不写 SQL。

**禁止行为**（Codex 特别容易犯）：
- 用户刚在表选择器里点了 `iot_ar_device_client`，就**直接**生成 SQL 并宣布完成。
- 因为"全是默认值"而跳过摘要展示和 `request_user_input` 确认。
- 未经过确认选择前，生成 SQL、创建/覆盖 `output/*.sql`、或把 SQL 和汇报混在同一步里静默落盘。

---

## 五、执行方式

本表属于测试设备档案，只生成 SQL 文件，导入动作统一放到 `SKILL.md`「导入测试库与配置校验流程」。导入时必须使用 `config/database_test.env`。

禁止连接 `config/database.env` 查询或写入 `iot_ar_device_client`；标准库里通常没有这张业务档案表。

---

## 六、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行，主键是 `(device_no, device_type, client_id)`：

```sql
DELETE FROM iot_ar_device_client WHERE device_no = 'YOUR_DEVICE_NO' AND device_type = 8 AND client_id = 1;
INSERT INTO iot_ar_device_client (device_no, device_type, client_id, client_name, application_context_names, plaintext_security_control, security_policy, auth_id, security_suite, hls_password, global_unicast_ekey, global_broadcast_ekey, authentication_key, master_key, is_default, enable_invocation_counter, security_protection_type, general_signing, lls_password, lls_password_id, global_unicast_ekey_id, global_broadcast_ekey_id, authentication_key_id, master_key_id, hls_password_id) VALUES ('YOUR_DEVICE_NO', 8, 1, 'MC', 3, 3, 108, 5, 0, null, 'AZ7EYdW9d6ikqIHzJdpxnLvfKCd4zd9kuqlX4xiGSX/y1bu2xT9stC66BZrk1k1Y', 'NXhLQNqYmlVUgOqEC0fQ16cq8i4NW2kppRD+QoD21XXy1bu2xT9stC66BZrk1k1Y', 'nRxmUlvJ0RusvTV5JvcEGcM6L6EXawS7LshZwnr8/Wby1bu2xT9stC66BZrk1k1Y', '73yc8/qGKISh5uvo7vT50bQ32ejAFVznKCMvxXuqezby1bu2xT9stC66BZrk1k1Y', 1, 1, 2, 0, null, null, null, null, null, null, null);
```

---

## 七、规则确认记录

| 问题 | 结论 |
|---|---|
| 本表是否用于标准库 | 否，只用于测试库设备档案 |
| 默认生成几个客户端 | 1 个，`client_id = 1` |
| device_no/device_type 来源 | 复用 `iot_ar_device` / `iot_sys_model` 已知值 |
| 是否直接执行写库 | 不直接执行，只生成到 `output/`；导入阶段统一使用 `config/database_test.env` |
| 默认配置能否静默采用 | **不能**。必须先展示完整摘要表（含四条测试密钥全文），再用 `request_user_input` 确认；确认前禁止写 `output/*.sql` |
| Codex 常见误行为 | 用户选了这张表就立即生成 SQL 结束——这是错误流程，必须走第四节摘要+确认 |
