# IoT DLMS 配置校验工具

`iot_config_check.py` 是给 `dlms-integration` skill 调用的独立 CLI 工具，不依赖 skill 目录或项目内 `config/settings.py`。所有输入都通过命令行参数、环境变量或配置文件传入。

它按 IoT 表结构校验三类问题：

1. 捕获对象：`iot_sys_ptl_profile_detail` 是否能匹配 `iot_sys_ptl_obis`，匹配到的 `iot_sys_ptl_obis.register_id` 是否使用短码形式，以及可选地与设备/API 返回的捕获对象列表对比。
2. 数据类型：`iot_sys_ptl_obis.data_type_int` 是否为空或占位，且可选地与设备/API 返回 `dataItemType` 对比。
3. 单位量纲：class 3/4/5 的 value 属性是否有 scaler/unit 属性，`unit` 是否有 `iot_sys_ptl_uom` 显示配置，且可选地与设备/API 返回 `unit/scalar` 对比。

## 依赖

```powershell
pip install psycopg2 requests
```

如果只做 DB 静态检查，`requests` 可不安装；如果使用 `--request-url` 或 `--get-common-template` 做 live API 对比，则需要 `requests`。

## 数据库配置

支持 `.env`：

```env
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=iot_xxx
DB_USER=empower
DB_PASSWORD=******
DB_SCHEMA=public
```

也支持 JSON：

```json
{
  "db": {
    "host": "127.0.0.1",
    "port": 5432,
    "name": "iot_xxx",
    "user": "empower",
    "password": "******",
    "schema": "public"
  }
}
```

同样可以用命令行传入 `--db-host`、`--db-port`、`--db-name`、`--db-user`、`--db-password`、`--db-schema`。

## API 配置（可选）

如果只做 DB 静态检查，不需要 API 配置。要做 live API 对比时，可以用 `--api-config` 指向 `config/api_test.env`，避免每次手动输入 API 地址：

```env
API_MODE=request-message
REQUEST_URL=http://127.0.0.1:8080/api/v1/Request/RequestMessage
API_DEVICE_TYPE=METER
API_SOURCE=MDM
BUSINESS_TYPE=GET_COMMON
CLIENT_ID=1
ACCESS_SELECTOR=0
TIMEOUT=30
```

也支持旧 GET 模板模式：

```env
API_MODE=get-template
GET_COMMON_TEMPLATE=http://127.0.0.1:8080/Mdm/getCommon?deviceType={device_type}&deviceNo={device_no}&taskType=0&classId={class_id}&attributeId={index_id}&obis={obis}
TIMEOUT=30
```

CLI 参数优先级高于 `--api-config`，例如临时传 `--request-url` 会覆盖配置文件里的 `REQUEST_URL`。

`TIMEOUT`（或 `--timeout`）是**单次 HTTP 请求**超时，默认 30 秒。API 对比会对大量 OBIS 逐条发请求，整体脚本运行时间可能达到数分钟。

## OpenCode / Agent 执行超时

由 skill 调用本工具时，agent shell 的 `block_until_ms` 控制**整条命令**最长等待时间（与上面的 `TIMEOUT` 无关）：

| 模式 | 默认 `block_until_ms` |
|---|---|
| DB 静态检查（无 `--api-config`） | 120000（2 分钟） |
| Live API 对比（带 `--api-config`） | **600000（10 分钟）** |

若 10 分钟内仍未完成，agent 应询问用户是否以 15 分钟重试，或跳过 API 对比。

## 常用命令

推荐校验顺序：

1. 先做 DB 静态检查，不传 `--api-config`，确认库表配置自身一致。
2. 静态检查通过后，再做 live API 对比，追加 `--api-config config/api_test.env`，读取真实设备/API 返回值与数据库配置对比。

按设备号校验，自动从 `iot_ar_device` 和 `iot_sys_model` 解析 `product_code`、`model_code`、`ptl_type`：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --device-no 011261900005 --output-dir check/output/011261900005
```

如果设备档案还没写入，可直接传 `product_code` 和 `ptl_type`：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --product-code 04010A04_1_10 --ptl-type 04010A04 --output-dir check/output/04010A04
```

只检查捕获对象：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --product-code 04010A04_1_10 --ptl-type 04010A04 --checks capture
```

检查当前协议下所有 OBIS 的数据类型和单位量纲，而不只检查曲线捕获对象：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --product-code 04010A04_1_10 --ptl-type 04010A04 --attribute-scope all
```

## Live API 对比

Live API 对比不是默认步骤。只有 DB 静态检查通过后，或者用户明确要求读取真实表/API 数据时，才传 `--api-config` 或 `--request-url` / `--get-common-template`。

### IoT 标准 RequestMessage 模式

根据 `check/IoT-Api接口标准格式.docx`，IoT 标准读取接口是统一的同步任务接口：

```text
POST /api/v1/Request/RequestMessage
serviceType = GET_COMMON
```

脚本默认使用这个模式。它会按 `registerId` 构造请求体：

```json
{
  "header": {
    "correlationId": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
    "messageId": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
    "createTime": "260708140530",
    "serviceType": "GET_COMMON",
    "businessType": "GET_COMMON",
    "source": "MDM",
    "messageType": "REQUEST",
    "securityLevel": "0",
    "asyncReplyFlag": false
  },
  "payload": [
    {
      "deviceNo": "011261900005",
      "deviceType": 1,
      "transactionId": "c3d4e5f6-a7b8-9012-cdef-123456789012",
      "data": [
        {
          "registerId": "0300",
          "featurePoint": "",
          "accessSelector": 0,
          "parameter": null,
          "clientId": 1
        }
      ]
    }
  ]
}
```

示例：

```powershell
python check/iot_config_check.py `
  --config _skill/dlms-integration/config/database_test.env `
  --device-no 011261900005 `
  --api-config _skill/dlms-integration/config/api_test.env `
  --output-dir check/output/live_011261900005
```

可选参数：

| 参数 | 说明 |
| --- | --- |
| `--api-config` | 可选 API 配置文件，支持 `.env` 或 JSON；CLI 参数会覆盖配置文件 |
| `--request-url` | IoT 标准 POST 地址，通常是 `/api/v1/Request/RequestMessage` |
| `--api-device-type` | 请求体中的 `payload[].deviceType`，如 `METER` 或 `1` |
| `--business-type` | 文档说明为调用方自定义并原样返回，默认 `CHECK_CONFIG` |
| `--api-source` | 请求体 `header.source`，默认 `MDM` |
| `--client-id` | 可选，写入 `data[].clientId` |
| `--access-selector` | 默认 `0`，写入 `data[].accessSelector` |

### 旧 GET 模板兼容模式

如果目标环境仍保留类似旧 HES 的 GET 接口，可以使用兼容模式传 URL 模板。脚本会替换以下占位符：

- `{device_no}`
- `{device_type}`
- `{product_code}`
- `{ptl_type}`
- `{obis}`
- `{class_id}`
- `{index_id}`

示例：

```powershell
python check/iot_config_check.py `
  --config _skill/dlms-integration/config/database_test.env `
  --device-no 011261900005 `
  --api-config _skill/dlms-integration/config/api_test.env `
  --output-dir check/output/live_011261900005
```

如果没有 live API，脚本仍会做 DB 静态检查：捕获对象是否能关联 register、数据类型是否为空/占位、class 3/4/5 是否有 scaler/unit 属性、unit 是否存在显示配置。

## actual JSON 对比

如果 skill 或其他脚本已经拿到了设备实际返回，也可以写成 JSON 交给工具对比：

```json
{
  "capture_objects": {
    "D1": [
      {"obis": "1.0.1.8.0.255", "class_id": 3, "index_id": 2}
    ]
  },
  "attributes": {
    "A+": {"data_type_int": 6, "unit": 30, "scalar": -2},
    "1.0.1.8.0.255|3|2": {"data_type_int": 6, "unit": 30, "scalar": -2}
  }
}
```

调用：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --device-no 011261900005 --actual-json actual.json
```

## 输出

每次运行会在 `--output-dir` 下生成：

| 文件 | 用途 |
| --- | --- |
| `result.json` | 给 skill 读取的结构化结果，包含 `comparison_rows` 和 `issues` |
| `report.md` | 给人看的 Markdown 报告，包含 Register 对比表和问题列表 |

`comparison_rows` 会把同一个 registerId 的 DB 配置和 API 返回收拢到一行，便于 skill 直接判断差异：

| 字段 | 说明 |
| --- | --- |
| `register_id`、`obis`、`class_id`、`index_id` | 当前校验对象 |
| `db_data_type`、`db_unit`、`db_scalar` | 数据库配置值 |
| `api_data_type`、`api_unit`、`api_scalar` | API 或 `actual-json` 返回值 |
| `get_common` | 读取状态，`1` 表示读到，`NA` 表示读取失败；datatype live 读取会先完整跑完一轮，失败项再重试一次 |
| `result` | `PASS`、`FAIL`、`NOT_READ`、`READ_FAILED` |
| `differences` | 差异字段，如 `data_type`、`unit`、`scalar`、`missing_scalar_attr`、`read_attribute_value_failed` |

静态检查会把捕获对象匹配到的 `iot_sys_ptl_obis.register_id` 中形如 `class_obis_registerType_index` 的长码（例如 `3_1.0.1.8.0.255_0_2`）列为 `capture` 错误。`iot_sys_ptl_obis.register_id` 应使用短码（例如 `0300`、`TCAP`），发现长码时需要先修正 OBIS 表中的 `register_id`。

示例：

```json
{
  "comparison_rows": [
    {
      "register_id": "0300",
      "obis": "1.0.1.8.0.255",
      "class_id": 3,
      "index_id": 2,
      "db_data_type": 6,
      "db_unit": 30,
      "db_scalar": 0,
      "api_data_type": 6,
      "api_unit": 30,
      "api_scalar": 0,
      "get_common": 1,
      "rw": "r",
      "result": "PASS",
      "differences": []
    }
  ]
}
```

标准输出也会打印一行 JSON 摘要：

```json
{"status": "PASS", "summary": {"errors": 0, "warnings": 0, "info": 0}, "output_dir": "check/output"}
```

退出码：

| 退出码 | 含义 |
| --- | --- |
| `0` | 通过 |
| `1` | 校验完成但存在 error，或开启 `--fail-on-warning` 后存在 warning |
| `2` | 参数、配置、依赖或运行异常 |

## skill 调用建议

skill 中建议按以下顺序调用：

1. 集成 SQL 生成/写入完成后，确定 `device_no` 或 `product_code + ptl_type`。
2. 调用本工具。
3. 优先读取 `result.json`：
   - `status`
   - `summary.errors`
   - `summary.warnings`
   - `issues[]`
4. 如果要展示给用户，再引用 `report.md`。

最小调用示例：

```powershell
python check/iot_config_check.py --config _skill/dlms-integration/config/database_test.env --product-code <PRODUCT_CODE> --ptl-type <PTL_TYPE> --output-dir check/output/<PRODUCT_CODE>
```

