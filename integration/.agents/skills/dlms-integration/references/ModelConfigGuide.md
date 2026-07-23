# iot_sys_model_config 设备型号配置表 — 集成指南

> 基于 HES v5.0.0 代码分析 + 已集成生产数据（17 个型号）总结。
> 本文档面向新设备型号集成，告诉你**需要提供什么信息**、**哪些可直接用默认值**、**怎么配置**。

---

## 目录

1. [表结构](#1-表结构)
2. [集成流程总览](#2-集成流程总览)
3. [第一步：必填 4 项（档案同步依赖）](#3-第一步必填-4-项档案同步依赖)
4. [第二步：客户端配置（按需选配）](#4-第二步客户端配置按需选配)
5. [第三步：采集任务配置（按需选配）](#5-第三步采集任务配置按需选配)
6. [第四步：特殊功能配置（按需选配）](#6-第四步特殊功能配置按需选配)
7. [config_code 完整速查表](#7-config_code-完整速查表)
8. [实际集成示例](#8-实际集成示例)
9. [firm_ver 版本控制说明](#9-firm_ver-版本控制说明)
10. [DEV_COMMUNICATION_SECURITY_PARAM 安全参数详解](#10-dev_communication_security_param-安全参数详解)
11. [枚举值参考](#11-枚举值参考)
12. [常见问题排查](#12-常见问题排查)
13. [代码来源索引](#13-代码来源索引)

---

## 1. 表结构

**主键**：`(model_code, config_code, firm_ver)`

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|:----:|--------|------|
| `model_code` | varchar(100) | ✅ PK | — | 型号代码，关联 `iot_sys_model.model_code` |
| `config_code` | varchar(100) | ✅ PK | — | 配置项名称，见下方完整列表 |
| `config_value` | varchar(2000) | — | — | 配置项值（纯文本 / 数字 / JSON） |
| `description` | varchar(500) | — | — | 描述说明（不影响业务逻辑，**建议填写**：记录配置原因，如"高安全模板，3客户端加密"，便于后人维护） |
| `firm_ver` | varchar(200) | ✅ PK | `'NULL'` | 固件版本号，`'NULL'` = 不区分版本 |
| `category_code` | varchar(100) | — | — | 配置类别标签：`HES` / `APP` / `AMI`（仅管理分类） |

---

## 2. 集成流程总览

新接入一个设备型号，配置分为 **4 步**，由必到选：

```
┌─────────────────────────────────────────────────────────────────────────┐
│ 第一步：必填 4 项（不配则档案同步失败）                                    │
│   DEV_COMMUNICATION_MODE / DEV_FEP_TYPE / DEV_PROTOCOL_TYPE            │
│   DEV_COMMUNICATION_SECURITY_PARAM                                      │
│ + 可选联动开关（当前无生产案例）：                                         │
│   DEV_IS_FC_CACHE / DEV_IS_SAP_CONN / DEV_IS_DCU_PACKAGE_CONN          │
│   DEV_IS_HAND_SHAKE                                                     │
├─────────────────────────────────────────────────────────────────────────┤
│ 第二步：客户端配置（推荐配置，不配则部分功能受限）                            │
│   CLIENT.HES_CLIENT_USE / CLIENT.PUBLIC_CLIENT_DEFAULT                  │
│   CLIENT.DCU_CLIENT_DEFAULT / CLIENT.HES_CLIENT_DEFAULT                 │
│   CLIENT.SECURITY_PROTECTION_TYPE / CLIENT.GENERAL_SIGNING              │
├─────────────────────────────────────────────────────────────────────────┤
│ 第三步：采集任务配置（推荐配置，影响定时任务生成和数据推送）                    │
│   COLLECT_DATA_TYPE / HES.PROFILE_TOPIC / ENABLE_MANUAL_REGISTER        │
│   GET_WITH_LIST_MAX_COUNT / COMMON_INTERVAL_BETWEEN_GET_SET             │
├─────────────────────────────────────────────────────────────────────────┤
│ 第四步：特殊功能配置（仅特定场景需要）                                      │
│   CheckedDataType / HES.FRAME_COUNTER / HES.AUTOMATIC_REGISTRATION      │
│   CLIENT.FUNC_CLIENT / CLIENT.PROTOCOL_CONFIG / SET_PACKAGE_SIZE        │
│   DEVICE_COMM_PARAM.APP_CTXT_ID / DCU_COMM_PARAM.DEVICE_TYPE           │
│   FOTA_UPGRADE.* / HES.DCU_ASYNC_REPAIR                                 │
└─────────────────────────────────────────────────────────────────────────┘
```

**你需要提供的信息**：

| 信息 | 你需要决定什么 | 影响哪些配置 |
|------|--------------|-------------|
| 设备类型 | 电表？水表？气表？ | `DEV_COMMUNICATION_MODE`、`DEV_FEP_TYPE` |
| 协议类型 | DLMS？OMS？SILIAN2？SZDN？ | `DEV_PROTOCOL_TYPE` |
| DLMS 客户端列表 | 设备支持哪些 client_id（如 1,2,16,48,80,102） | `CLIENT.HES_CLIENT_USE`、`DEV_COMMUNICATION_SECURITY_PARAM` |
| 安全策略 | 每个客户端的加密等级和认证方式 | `DEV_COMMUNICATION_SECURITY_PARAM` |
| 数据推送 Topic | 采集数据推送到哪个 Kafka Topic | `HES.PROFILE_TOPIC` |

---

## 3. 第一步：必填 4 项（档案同步依赖）

> **不配置这 4 项，AMI 同步设备档案时会直接报错失败。**
>
> 错误信息：`for relative field(xxx) of model_code(xxx), the configuration in table iot_sys_model_config is not exist.`

### 3.1 DEV_COMMUNICATION_MODE — 通信模式

| 你需要提供的信息 | 设备是长在线（电表）还是短在线（水气表）还是 NS 缓存？ |
|-----------------|-----------------------------------------------------|

| config_value | 含义 | 适用设备 | 生产数据中的型号举例 |
|:------------:|------|---------|-------------------|
| `1` | 长在线（任务直接下发） | MA309MH4LSA, MA309M-CT, MA110M, MA309M, AJ102C | 电表 |
| `2` | 短在线（事件驱动，设备开窗才下发） | MA408_03, RU66L_03, MA408_02, MA408, MA408K, JADE_58_NB, 6200s2, dgs1000, dn100, SZDN | 水表/气表/部分电表 |
| `3` | NS 缓存（任务缓存在第三方平台） | JADE_MBus | OMS 设备 |

### 3.2 DEV_FEP_TYPE — FEP 网关类型

| 你需要提供的信息 | 设备连接哪个 FEP 网关？ |
|-----------------|----------------------|

| config_value | 含义 | 生产数据中的型号举例 |
|:------------:|------|-------------------|
| `0` | DLMS 电表通用 FEP | MA309MH4LSA, MA309M-CT, MA110M, MA309M, AJ102C |
| `3` | 水气设备 FEP | MA408_03, RU66L_03, MA408_02, MA408, MA408K, SZDN |
| `4` | OMS 设备 FEP | JADE_MBus |
| `6` | SILIAN2 协议 FEP | 6200s2, dgs1000, dn100 |

### 3.3 DEV_PROTOCOL_TYPE — 协议类型

| 你需要提供的信息 | 设备使用什么通信协议？ |
|-----------------|---------------------|

| config_value | 含义 | 生产数据中的型号举例 |
|:------------:|------|-------------------|
| `DLMS` | DLMS/COSEM 协议（主流） | 大多数型号 |
| `OMS` | OMS 协议（欧洲水气表标准） | JADE_MBus |
| `SILIAN2` | 四联协议 | 6200s2, dgs1000, dn100 |
| `SZDN` | 深圳电能协议 | SZDN |

### 3.4 DEV_COMMUNICATION_SECURITY_PARAM — 安全参数模板

| 你需要提供的信息 | 设备支持哪些 DLMS 客户端？每个客户端的安全策略是什么？ |
|-----------------|-----------------------------------------------------|

**用途**：AMI 同步设备档案时，若未携带 `iot_ar_device_client` 数据，系统自动使用此配置为设备创建默认的客户端安全参数。

**格式**：JSON 数组，每个元素对应一条 `iot_ar_device_client` 记录。详见 [安全参数详解](#10-dev_communication_security_param-安全参数详解)。

**实际数据中有 3 种典型模板**：

**模板 A — 高安全（电表，如 MA309MH4LSA、MA110M）**：3 个客户端，加密通信

```json
[
  {"client_id":16,"application_context_names":1,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":0,"enable_invocation_counter":0,"security_protection_type":1,"general_signing":0},
  {"client_id":1,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":1,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0},
  {"client_id":2,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":0,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0}
]
```

**模板 B — 高安全多客户端（水表，如 MA408、RU66L）**：3 个客户端，含 102 号

```json
[
  {"client_id":16,"application_context_names":1,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":0,"enable_invocation_counter":0,"security_protection_type":0,"general_signing":0},
  {"client_id":2,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":1,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0},
  {"client_id":102,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":0,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0}
]
```

**模板 C — 无加密（简单设备，如 6200s2、dgs1000、JADE_MBus）**：1-2 个客户端，不加密

```json
[
  {"client_id":16,"application_context_names":0,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":1,"enable_invocation_counter":0,"security_protection_type":0,"general_signing":0}
]
```

### 3.5 档案同步可选联动开关（当前无生产案例，代码已支持）

> 以下 4 项在 AMI 同步档案时**允许不配置**（不配则对应字段使用 DB 默认值 `0`）。当接入需要 DCU 预连接、应用层透传、握手协商的新型号设备时需要配置。
>
> 代码位置：`SynchArchiveFromAMI.cs` 第 168-173 行

| config_code | 含义 | config_value | 对应 `iot_ar_device` 字段 | 何时需要配置 |
|-------------|------|:------------:|--------------------------|-------------|
| `DEV_IS_FC_CACHE` | Frame Counter 缓存开关 | `0` 或 `1` | `is_fc_cache` | 设备需要缓存 FC 值时设为 `1` |
| `DEV_IS_SAP_CONN` | DCU 预连接模式开关 | `0` 或 `1` | `is_sap_conn` | 设备使用 DCU 预连接模式时设为 `1` |
| `DEV_IS_DCU_PACKAGE_CONN` | DCU 应用层透传模式开关 | `0` 或 `1` | `is_dcu_package_conn` | 设备使用 DCU 应用层透传时设为 `1` |
| `DEV_IS_HAND_SHAKE` | 应用层握手开关 | `0` 或 `1` | `is_hand_shake` | 建立应用层连接前需握手时设为 `1` |

---

## 4. 第二步：客户端配置（按需选配）

> 不配置不会导致档案同步失败，但新建设备档案时 `public_client_id`、`dcu_client_id` 等字段将为 null，需后续手动补充或由 AMI 消息携带。

| config_code | 含义 | 需要你提供什么 | 典型默认值 | 生产数据出现频率 |
|-------------|------|--------------|-----------|----------------|
| `CLIENT.HES_CLIENT_USE` | HES 加载的 DLMS 客户端 ID 列表 | 设备支持哪些 client_id？ | `1,16` 或 `16,1` | **几乎所有型号**（14/17） |
| `CLIENT.PUBLIC_CLIENT_DEFAULT` | 同步档案时 `public_client_id` 默认值 | 公共客户端 ID 是多少？ | `16` | 多数型号（7/17） |
| `CLIENT.DCU_CLIENT_DEFAULT` | 同步档案时 `dcu_client_id` 默认值 | DCU 抄读用哪个客户端？ | `1` | 部分型号（4/17） |
| `CLIENT.HES_CLIENT_DEFAULT` | HES 默认使用的客户端 ID | 默认用哪个客户端通信？ | `1` 或 `48` | 部分型号（5/17） |
| `CLIENT.SECURITY_PROTECTION_TYPE` | 客户端安全保护类型 | 安全保护级别？ | `0` 或 `4` | 部分型号（6/17） |
| `CLIENT.GENERAL_SIGNING` | 数据签名标识 | 是否需要数据签名？ | `0`（不签名） | 部分型号（6/17） |

**说明**：
- `CLIENT.HES_CLIENT_USE` 值是逗号分隔的客户端 ID 列表，需与 `DEV_COMMUNICATION_SECURITY_PARAM` 中定义的 `client_id` 一致
- `CLIENT.PUBLIC_CLIENT_DEFAULT` 和 `CLIENT.DCU_CLIENT_DEFAULT` 仅在 AMI 同步档案时消息未携带这些字段时生效

---

## 5. 第三步：采集任务配置（按需选配）

> 影响定时任务生成、数据推送。不配置时使用系统默认行为。

| config_code | 含义 | 需要你提供什么 | 典型默认值 | 生产数据出现频率 |
|-------------|------|--------------|-----------|----------------|
| `COLLECT_DATA_TYPE` | 允许采集的数据类型 | 设备支持哪些数据类型？ | `.DAILY.MONTHLY.ELP.PQLP.EVENT.EVENTDAILY.` | **多数型号**（12/17） |
| `HES.PROFILE_TOPIC` | 曲线类型 → Kafka Topic 映射 | 每种曲线数据推送到哪个 Topic？ | 见下方示例 | 部分型号（8/17） |
| `ENABLE_MANUAL_REGISTER` | 是否允许手动注册设备 | 需要手动注册功能吗？ | `true` | 部分型号（5/17） |
| `GET_WITH_LIST_MAX_COUNT` | DLMS GET_WITH_LIST 批量读取上限 | 单批最多读多少个 OBIS？ | `15` 或 `0`（禁用批量） | 部分型号（5/17） |
| `COMMON_INTERVAL_BETWEEN_GET_SET` | 连续读写操作间隔（毫秒） | 设备响应需要间隔吗？ | `1000` 或 `0` | 少数型号（2/17） |

### COLLECT_DATA_TYPE 可选值

数据类型用 `.` 分隔的标签字符串，可包含：

| 标签 | 含义 |
|------|------|
| `DAILY` | 日冻结数据 |
| `MONTHLY` | 月冻结数据 |
| `ELP` | 电能曲线（Energy Load Profile） |
| `PQLP` | 电能质量曲线（Power Quality Load Profile） |
| `EVENT` | 事件数据 |
| `EVENTDAILY` | 日事件数据 |

**典型值**：`.DAILY.MONTHLY.ELP.PQLP.EVENT.EVENTDAILY.`（前后带 `.`）

### HES.PROFILE_TOPIC 典型值

**水气表标准配置**（所有水气型号通用）：

```json
[
  {"profileType":1,"profileSubType":null,"topic":"wms-data-daily-push"},
  {"profileType":2,"profileSubType":null,"topic":"wms-data-monthly-compress-push"},
  {"profileType":3,"profileSubType":0,"topic":"wms-data-profile-compress-push"},
  {"profileType":3,"profileSubType":1,"topic":"wms-data-profile-compress-push"},
  {"profileType":4,"profileSubType":null,"topic":"wms-data-event-push"},
  {"profileType":5,"profileSubType":null,"topic":"wms-data-event-push"},
  {"profileType":7,"profileSubType":null,"topic":"wms-data-instant-push"},
  {"profileType":11,"profileSubType":null,"topic":"wms-data-communication-quality-push"},
  {"profileType":13,"profileSubType":null,"topic":"wms-data-hourly-push"},
  {"profileType":15,"profileSubType":null,"topic":"wms-data-15minute-push"}
]
```

| profileType | 含义 |
|:-----------:|------|
| `1` | 日冻结（Daily） |
| `2` | 月冻结（Monthly） |
| `3` | 负荷曲线（Load Profile），profileSubType: 0=LP, 1=QP |
| `4` | 事件（Event） |
| `5` | 事件日冻结（Event Daily） |
| `7` | 瞬时量（Instant） |
| `11` | 通信质量（Communication Quality） |
| `13` | 小时冻结（Hourly） |
| `15` | 15 分钟冻结（15-minute） |

---

## 6. 第四步：特殊功能配置（按需选配）

> 仅特定设备类型或特定项目需要，大部分集成不需要配置。

| config_code | 含义 | 何时需要 | 需要你提供什么 | 典型值 | 出现频率 |
|-------------|------|---------|--------------|--------|---------|
| `CheckedDataType` | 是否校验捕获对象数据类型 | 需要校验曲线数据类型时 | `0` 或 `1` | 见下方说明 | 无生产数据 |
| `HES.FRAME_COUNTER` | Frame Counter 维护的 OBIS RegisterId | 需要防重放攻击的设备 | OBIS 表中的 registerId | `FRAME_COUNTER_1` | 仅水表（3/17） |
| `HES.AUTOMATIC_REGISTRATION` | 自动注册触发配置 | Push 设备需自动注册 | 触发 Push OBIS、连接类型、通信类型 | `{"pushObis":"0.0.25.9.0.255","connType":"1","commType":"88"}` | 仅水表（3/17） |
| `CLIENT.FUNC_CLIENT` | 功能与客户端映射 | 不同功能需用不同客户端 | 功能码到客户端 ID 的映射 | `[{"func":"9300,0300","client":"16"}]` | 极少（1/17） |
| `CLIENT.PROTOCOL_CONFIG` | Push 数据封装格式 | OMS 等非标准 Push 格式 | 格式模板列表 | 见 JADE_MBus 实际数据 | 极少（1/17） |
| `SET_PACKAGE_SIZE` | DLMS 数据包大小限制 | 设备缓冲区有限 | 包大小（字节） | `1024` | 极少（1/17） |
| `DEVICE_COMM_PARAM.APP_CTXT_ID` | 设备应用上下文 ID | 非标准应用上下文 | 应用上下文 ID | `1` | 极少（1/17） |
| `FOTA_UPGRADE.*` | FOTA 固件升级参数 | 需要远程固件升级 | 对应 OBIS 的 registerId | 见 [FOTA 配置](#fota-固件升级配置) | 无生产数据 |
| `HES.DCU_ASYNC_REPAIR` | DCU 异步补采 | DCU 需要按版本异步补采 | registerId + firm_ver 配合 | — | 无生产数据 |
| `DCU_COMM_PARAM.DEVICE_TYPE` | DCU 子设备类型 | DCU 通讯参数封装 | 设备类型字节值 | 见下方取值表 | 无生产数据 |

> ⚠️ **命名易混淆提醒**：`DEVICE_COMM_PARAM.APP_CTXT_ID` 和 `DCU_COMM_PARAM.DEVICE_TYPE` 前缀非常相似但含义不同。config_code 是纯字符串，**拼写错误不会报错，只会静默当作"未配置"处理**。请仔细核对大小写和前缀。

### CheckedDataType — 捕获对象数据类型校验

控制曲线数据采集时是否校验 DLMS 数据类型。不配置时默认**不校验**。

| config_value | 含义 | 说明 |
|:------------:|------|------|
| `0` | 不校验（默认） | 采集时不验证数据类型，兼容性好 |
| `1` | 校验 | 严格校验曲线捕获对象的 DLMS 数据类型，类型不匹配时记录错误 |

**何时需要开启**：当设备返回的数据类型与 `iot_sys_ptl_obis.data_type_int` 配置不一致导致解析异常时，可开启校验以便定位问题。

### DCU_COMM_PARAM.DEVICE_TYPE — DCU 子设备类型取值表

用于 DCU 封装通讯参数时标识子设备类型。`config_value` 填十进制整数。

| config_value | 十六进制 | 含义 |
|:------------:|:--------:|------|
| `0` | `0x00` | 单相表（默认值，不配置时使用） |
| `1` | `0x01` | 三相四线表 |
| `17` | `0x11` | 三相三线表 |
| `2` | `0x02` | CT 表 |
| `48` | `0x30` | 中继器（Repeater） |

代码来源：`HesDefine.cs` 第 976-992 行（`CON_DEV_TYPE_*` 常量），`ParseComplexParameter.cs` 第 1034-1049 行（`ParseExDeviceTypeToDcuType` 转换方法）。

### FOTA 固件升级配置

| config_code | 含义 | 默认 OBIS |
|-------------|------|-----------|
| `FOTA_UPGRADE.SET_URL_HTTP` | HTTP 升级 URL 寄存器 | `0.1.94.31.22.255` |
| `FOTA_UPGRADE.SET_URL_FTP` | FTP 升级 URL 寄存器 | `0.1.94.31.21.255` |
| `FOTA_UPGRADE.SET_FILE_PATH__FTP` | FTP 文件路径寄存器 | `0.1.94.31.23.255` |
| `FOTA_UPGRADE.ENABLE_UPGRADE` | 使能升级寄存器 | `0.2.10.0.1.255` |
| `FOTA_UPGRADE.READ_VERSION` | 读取版本号寄存器 | **无默认值，需配置** |
| `FOTA_UPGRADE.READ_UPGRADE_STATUS` | 读取升级状态寄存器 | `0.1.94.31.24.255` |

`config_value` 填 `iot_sys_ptl_obis` 表中的 `register_id`，非 OBIS 码。若设备升级 OBIS 与默认值相同则无需配置。

---

## 7. config_code 完整速查表

| config_code | 分类 | 必填 | 生产出现 | config_value 类型 | 一句话说明 |
|-------------|------|:----:|:--------:|-------------------|-----------|
| `DEV_COMMUNICATION_MODE` | 档案同步 | ✅ | 17/17 | 数字 `1`/`2`/`3` | 长在线/短在线/NS缓存 |
| `DEV_FEP_TYPE` | 档案同步 | ✅ | 17/17 | 数字 `0`/`3`/`4`/`6` | FEP 网关类型 |
| `DEV_PROTOCOL_TYPE` | 档案同步 | ✅ | 17/17 | 字符串 | 协议名称 |
| `DEV_COMMUNICATION_SECURITY_PARAM` | 档案同步 | ✅ | 14/17 | JSON 数组 | 客户端安全参数模板 |
| `DEV_IS_FC_CACHE` | 档案同步 | 可选 | 0/17 | `0`/`1` | FC 缓存开关 |
| `DEV_IS_SAP_CONN` | 档案同步 | 可选 | 0/17 | `0`/`1` | DCU 预连接模式 |
| `DEV_IS_DCU_PACKAGE_CONN` | 档案同步 | 可选 | 0/17 | `0`/`1` | DCU 透传模式 |
| `DEV_IS_HAND_SHAKE` | 档案同步 | 可选 | 0/17 | `0`/`1` | 应用层握手开关 |
| `CLIENT.HES_CLIENT_USE` | 客户端 | 推荐 | 14/17 | 逗号分隔数字 | HES 加载的客户端列表 |
| `CLIENT.PUBLIC_CLIENT_DEFAULT` | 客户端 | 可选 | 7/17 | 数字 | 公共客户端 ID 默认值 |
| `CLIENT.DCU_CLIENT_DEFAULT` | 客户端 | 可选 | 4/17 | 数字 | DCU 客户端 ID 默认值 |
| `CLIENT.HES_CLIENT_DEFAULT` | 客户端 | 可选 | 5/17 | 数字 | HES 默认客户端 ID |
| `CLIENT.SECURITY_PROTECTION_TYPE` | 客户端 | 可选 | 6/17 | 数字 | 安全保护类型 |
| `CLIENT.GENERAL_SIGNING` | 客户端 | 可选 | 6/17 | `0` | 数据签名标识 |
| `COLLECT_DATA_TYPE` | 采集任务 | 推荐 | 12/17 | 标签字符串 | 允许采集的数据类型 |
| `HES.PROFILE_TOPIC` | 采集任务 | 推荐 | 8/17 | JSON 数组 | 曲线→Topic 映射 |
| `ENABLE_MANUAL_REGISTER` | 采集任务 | 可选 | 5/17 | `true`/`false` | 是否允许手动注册 |
| `GET_WITH_LIST_MAX_COUNT` | 采集任务 | 可选 | 5/17 | 数字 | 批量读取上限 |
| `COMMON_INTERVAL_BETWEEN_GET_SET` | 采集任务 | 可选 | 2/17 | 数字(ms) | 连续操作间隔 |
| `HES.FRAME_COUNTER` | 特殊功能 | 可选 | 3/17 | registerId | Frame Counter OBIS |
| `HES.AUTOMATIC_REGISTRATION` | 特殊功能 | 可选 | 3/17 | JSON 对象 | 自动注册触发配置 |
| `CLIENT.FUNC_CLIENT` | 特殊功能 | 可选 | 1/17 | JSON 数组 | 功能→客户端映射 |
| `CLIENT.PROTOCOL_CONFIG` | 特殊功能 | 可选 | 1/17 | JSON 对象 | Push 封装格式 |
| `SET_PACKAGE_SIZE` | 特殊功能 | 可选 | 1/17 | 数字(字节) | DLMS 数据包大小 |
| `DEVICE_COMM_PARAM.APP_CTXT_ID` | 特殊功能 | 可选 | 1/17 | 数字 | 应用上下文 ID |
| `CheckedDataType` | 特殊功能 | 可选 | 0/17 | `0`/`1` | 校验曲线捕获对象数据类型 |
| `FOTA_UPGRADE.SET_URL_HTTP` | FOTA | 可选 | 0/17 | registerId | HTTP 升级 URL 寄存器 |
| `FOTA_UPGRADE.SET_URL_FTP` | FOTA | 可选 | 0/17 | registerId | FTP 升级 URL 寄存器 |
| `FOTA_UPGRADE.SET_FILE_PATH__FTP` | FOTA | 可选 | 0/17 | registerId | FTP 文件路径寄存器 |
| `FOTA_UPGRADE.ENABLE_UPGRADE` | FOTA | 可选 | 0/17 | registerId | 使能升级寄存器 |
| `FOTA_UPGRADE.READ_VERSION` | FOTA | 可选 | 0/17 | registerId | 读版本号寄存器 |
| `FOTA_UPGRADE.READ_UPGRADE_STATUS` | FOTA | 可选 | 0/17 | registerId | 读升级状态寄存器 |
| `HES.DCU_ASYNC_REPAIR` | DCU | 可选 | 0/17 | registerId | DCU 异步补采（配合 firm_ver） |
| `DCU_COMM_PARAM.DEVICE_TYPE` | DCU | 可选 | 0/17 | 十六进制值 | DCU 子设备类型 |

---

## 8. 实际集成示例

### 示例 1：DLMS 电表（长在线）

参照型号：MA110M、MA309MH4LSA

```sql
-- ===== 必填 4 项 =====
-- 通信模式：长在线
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, description, firm_ver)
VALUES ('YOUR_MODEL', 'DEV_COMMUNICATION_MODE', '1', '通信模式: 长在线', 'NULL');

-- FEP 类型：DLMS 电表通用
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, description, firm_ver)
VALUES ('YOUR_MODEL', 'DEV_FEP_TYPE', '0', 'FEP类型: DLMS电表通用', 'NULL');

-- 协议类型
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, description, firm_ver)
VALUES ('YOUR_MODEL', 'DEV_PROTOCOL_TYPE', 'DLMS', '协议类型', 'NULL');

-- 安全参数：高安全模板（3个客户端）
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'DEV_COMMUNICATION_SECURITY_PARAM',
 '[{"client_id":16,"application_context_names":1,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":0,"enable_invocation_counter":0,"security_protection_type":1,"general_signing":0},{"client_id":1,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":1,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0},{"client_id":2,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":0,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0}]',
 'NULL');

-- ===== 推荐配置 =====
-- HES 加载的客户端列表（需与安全参数中的 client_id 一致）
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'CLIENT.HES_CLIENT_USE', '1,16,2', 'NULL');

-- 公共客户端默认值
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'CLIENT.PUBLIC_CLIENT_DEFAULT', '16', 'NULL');

-- DCU 客户端默认值
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'CLIENT.DCU_CLIENT_DEFAULT', '1', 'NULL');

-- 允许采集的数据类型
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, description, firm_ver)
VALUES ('YOUR_MODEL', 'COLLECT_DATA_TYPE', '.DAILY.MONTHLY.ELP.PQLP.EVENT.EVENTDAILY.', '可采集数据类型', 'NULL');

-- 允许手动注册
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'ENABLE_MANUAL_REGISTER', 'true', 'NULL');

-- 批量读取上限
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'GET_WITH_LIST_MAX_COUNT', '15', 'NULL');

-- 连续操作间隔
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_MODEL', 'COMMON_INTERVAL_BETWEEN_GET_SET', '1000', 'NULL');
```

### 示例 2：DLMS 水表（短在线，含 Push 功能）

参照型号：MA408_03、MA408_02

```sql
-- ===== 必填 4 项 =====
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'DEV_COMMUNICATION_MODE', '2', 'NULL');  -- 短在线

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'DEV_FEP_TYPE', '3', 'NULL');  -- 水气 FEP

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'DEV_PROTOCOL_TYPE', 'DLMS', 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'DEV_COMMUNICATION_SECURITY_PARAM',
 '[{"client_id":2,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":0,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0},{"client_id":1,"application_context_names":3,"plaintext_security_control":3,"security_policy":108,"auth_id":5,"security_suite":0,"is_default":1,"enable_invocation_counter":1,"security_protection_type":2,"general_signing":0},{"client_id":16,"application_context_names":1,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":0,"enable_invocation_counter":0,"security_protection_type":1,"general_signing":0}]',
 'NULL');

-- ===== 推荐配置 =====
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'CLIENT.HES_CLIENT_USE', '1,2,16', 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'COLLECT_DATA_TYPE', '.DAILY.MONTHLY.ELP.PQLP.EVENT.EVENTDAILY.', 'NULL');

-- ===== 水表特有：Frame Counter + 自动注册 + Push Topic =====
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'HES.FRAME_COUNTER', 'FRAME_COUNTER_1', 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'HES.AUTOMATIC_REGISTRATION', '{"pushObis":"0.0.25.9.0.255","connType":"1","commType":"88"}', 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_WATER_MODEL', 'HES.PROFILE_TOPIC', '[{"profileType":1,"profileSubType":null,"topic":"wms-data-daily-push"},{"profileType":2,"profileSubType":null,"topic":"wms-data-monthly-compress-push"},{"profileType":3,"profileSubType":0,"topic":"wms-data-profile-compress-push"},{"profileType":3,"profileSubType":1,"topic":"wms-data-profile-compress-push"},{"profileType":4,"profileSubType":null,"topic":"wms-data-event-push"},{"profileType":5,"profileSubType":null,"topic":"wms-data-event-push"},{"profileType":7,"profileSubType":null,"topic":"wms-data-instant-push"},{"profileType":11,"profileSubType":null,"topic":"wms-data-communication-quality-push"},{"profileType":13,"profileSubType":null,"topic":"wms-data-hourly-push"},{"profileType":15,"profileSubType":null,"topic":"wms-data-15minute-push"}]', 'NULL');
```

### 示例 3：OMS 设备（NS 缓存）

参照型号：JADE_MBus

```sql
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'DEV_COMMUNICATION_MODE', '3', 'NULL');  -- NS 缓存

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'DEV_FEP_TYPE', '4', 'NULL');  -- OMS FEP

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'DEV_PROTOCOL_TYPE', 'OMS', 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'DEV_COMMUNICATION_SECURITY_PARAM',
 '[{"client_id":16,"application_context_names":1,"plaintext_security_control":2,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":1,"enable_invocation_counter":0,"security_protection_type":2,"general_signing":0}]',
 'NULL');

INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'CLIENT.HES_CLIENT_USE', '1,2,16', 'NULL');

-- OMS Push 数据封装格式（需与实际设备协商确定）
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, firm_ver)
VALUES ('YOUR_OMS_MODEL', 'CLIENT.PROTOCOL_CONFIG', '{"format":["..."]}', 'NULL');
```

---

## 9. firm_ver 版本控制说明

`firm_ver` 是主键的一部分，用于同一配置项按固件版本区分取值。

| 场景 | firm_ver 值 | 效果 |
|------|-------------|------|
| 不区分版本（通用） | `'NULL'`（字符串） | 所有固件版本均使用此配置 |
| 版本特定 | 具体版本号如 `'2.0.10.0'` | 仅匹配该版本 |

- 同一 `(model_code, config_code)` 可有多条记录，`firm_ver='NULL'` 为默认，具体版本号为覆盖
- **当前所有 17 个已集成型号的 firm_ver 均为 `'NULL'`**
- 典型使用场景：`HES.DCU_ASYNC_REPAIR` 需要按 DCU 版本区分是否支持异步补采

---

## 10. DEV_COMMUNICATION_SECURITY_PARAM 安全参数详解

### JSON 字段与 iot_ar_device_client 表字段对应

JSON 中的 Key 直接映射到 `iot_ar_device_client` 表的列名（不区分大小写）。系统遍历 JSON 数组，为每个元素生成一条 `INSERT INTO iot_ar_device_client` 语句，并自动补充 `device_no` 和 `device_type`。

| JSON 字段 | 表字段 | 类型 | 含义 | 生产数据中常见值 |
|-----------|--------|------|------|----------------|
| `client_id` | `client_id` | int | DLMS 客户端 ID | `1`(public), `2`, `16`(管理), `48`, `80`, `102` |
| `application_context_names` | `application_context_names` | int | 应用上下文 | `0`=未指定, `1`=LN无加密, `3`=LN有加密 |
| `plaintext_security_control` | `plaintext_security_control` | int | 明文安全控制 | `0`=无, `2`=仅PDU, `3`=全部 |
| `security_policy` | `security_policy` | int | 安全策略 | `0`=无加密, `108`=`0110 1100`，请求/响应均认证+加密（bit2/3/5/6=1），不代表开启数字签名 |
| `auth_id` | `auth_id` | int | 认证级别 | `0`=无, `5`=GMAC |
| `security_suite` | `security_suite` | int | 安全套件 | `0`=AES-GCM 128 |
| `is_default` | `is_default` | int | 是否默认客户端 | `0`=否, `1`=是（加载档案时优先取默认） |
| `enable_invocation_counter` | `enable_invocation_counter` | int | 调用计数器 | `0`=不启用, `1`=启用（防重放） |
| `security_protection_type` | `security_protection_type` | int | 安全保护类型 | `0`=无, `1`=管理, `2`=加密, `4`=高级 |
| `general_signing` | `general_signing` | bigint | 数据签名 | `0`=不签名 |

### 从实际数据总结的安全等级模式

| 安全等级 | 客户端数 | security_policy | 典型用途 |
|---------|:--------:|:---------------:|---------|
| 无加密 | 1 | `0` | 简单设备、测试环境（6200s2, dgs1000） |
| 混合 | 3 | `0` + `108` | 多数正式设备：管理客户端不加密 + 其他客户端加密 |
| 全加密 | 3 | `108` | 高安全要求设备 |

---

## 11. 枚举值参考

### communication_mode 通信模式

| 值 | 常量 | 含义 | 任务表 |
|:--:|------|------|--------|
| `1` | `COMMUNICATION_MODE_ALWAYS_ONLINE` | 长在线 | `iot_task_run` |
| `2` | `COMMUNICATION_MODE_SHORT_ONLINE` | 短在线（事件驱动） | `iot_task_run_short_online` |
| `3` | `COMMUNICATION_MODE_CACHE_TO_NS` | NS 缓存 | `iot_task_run_ns_cache` |

### fep_type FEP 网关类型

| 值 | 常量 | 含义 | 生产型号 |
|:--:|------|------|---------|
| `0` | `FEP_TYPE_DLMS_METER_COMMON` | DLMS 电表通用 | MA309*, MA110M, AJ102C |
| `1` | `FEP_TYPE_DLMS_METER_LORANWAN` | LoRaWAN | （暂无） |
| `2` | `FEP_TYPE_DLMS_METER_LANDIS` | Landis+Gyr | （暂无） |
| `3` | `FEP_TYPE_WG` | 水气设备 | MA408*, RU66L*, SZDN |
| `4` | — | OMS 设备 | JADE_MBus |
| `6` | — | SILIAN2 协议 | 6200s2, dgs1000, dn100 |

### protocol_type 协议类型

| 值 | 含义 | 生产型号 |
|----|------|---------|
| `DLMS` | DLMS/COSEM（主流） | 大多数型号 |
| `OMS` | OMS（欧洲水气标准） | JADE_MBus |
| `SILIAN2` | 四联协议 | 6200s2, dgs1000, dn100 |
| `SZDN` | 深圳电能协议 | SZDN |

---

## 12. 常见问题排查

### 配置生效机制 ⚠️

**`iot_sys_model_config` 的配置在服务启动时一次性加载到内存缓存，运行期间不会自动刷新。**

具体机制：
- `MemoryCacheCenter`（单例）在构造函数中调用 `CacheInitFromDB()`，从数据库加载全表到 `c_ar_model_config_lst` 内存列表
- 之后所有 `GetMemCache<C_AR_MODEL_CONFIG>()` 查询都走内存，不再访问数据库
- `fepRefreshTimer` 每 60 秒刷新一次 FEP 列表，但**不刷新 model_config**
- **没有提供 model_config 的运行时刷新接口或定时刷新机制**

**结论**：插入或修改 `iot_sys_model_config` 记录后，**必须重启对应服务才能生效**：
- HES 核心服务（kfccore）— 重启以刷新 `KAIFA.Cache/MemoryCacheCenter` 中的缓存
- HesTaskGenerateService — 重启以刷新 `HesTaskGenerateService/Cache/MemoryCacheCenter` 中的缓存
- HesApi — 若涉及 API 侧读取配置，也需重启

### 问题排查表

| 错误/现象 | 原因 | 解决方案 |
|---------|------|----------|
| `configuration in table iot_sys_model_config is not exist` | 缺少 `DEV_COMMUNICATION_MODE` / `DEV_FEP_TYPE` / `DEV_PROTOCOL_TYPE` | 补充对应 config_code 记录 |
| `not exist security configuration for modelcode` | 缺少 `DEV_COMMUNICATION_SECURITY_PARAM` | 补充安全参数 JSON |
| 档案同步后 `communication_mode` 等字段为 null | AMI 消息未携带 + 未配置默认值 | 补充可选配置或确保 AMI 消息携带 |
| `CLIENT.HES_CLIENT_USE` 与安全参数不一致 | 客户端列表中有未在安全参数中定义的 client_id | 确保两者一致 |
| 定时任务未生成 | 缺少 `COLLECT_DATA_TYPE` 配置 | 补充采集数据类型配置 |
| 数据未推送到 Topic | 缺少 `HES.PROFILE_TOPIC` 配置 | 补充曲线→Topic 映射 |
| SQL 已执行但配置不生效 | 内存缓存未刷新 | **重启对应服务**（见上方"配置生效机制"） |
| 配置看起来正确但功能不工作 | config_code 拼写错误（纯字符串匹配，写错不会报错） | 仔细核对 config_code 大小写和前缀，如 `DEVICE_COMM_PARAM` ≠ `DCU_COMM_PARAM` |

---

## 13. 代码来源索引

| 代码文件 | 涉及的 config_code | 说明 |
|---------|-------------------|------|
| `KAIFA.HES.Public/HesDefine.cs:2046-2080` | 所有 `CONFIG_CODE_*` 常量 | 集中定义 config_code 字符串常量 |
| `KAIFA.DMBLL/SynchArchive/SynchArchiveFromAMI.cs:58-173` | `DEV_*`、`CLIENT.*` | 档案同步联动填充 |
| `KAIFA.DMBLL/SynchArchive/SynchArchiveFromAMI.cs:643-687` | `DEV_COMMUNICATION_SECURITY_PARAM` | 自动补齐客户端安全参数 |
| `CorePublic/Job_GET_CAPTURE_SCALAR_UNIT.cs:187-203` | `GET_WITH_LIST_MAX_COUNT`、`COMMON_INTERVAL_BETWEEN_GET_SET` | 采集任务读取配置 |
| `AsyncJobLib/JobType/Job_ProfileDcuAsync.cs:122` | `HES.DCU_ASYNC_REPAIR` | DCU 异步补采 |
| `AsyncJobLib/JobType/Job_AMIUpgradeFota.cs:148-239` | `FOTA_UPGRADE.*` | FOTA 固件升级 |
| `KAIFA.Service/UtilityHelper/FotaUpgradeParameter.cs` | `FOTA_UPGRADE.*` 常量和默认 OBIS | FOTA 参数定义 |
| `KAIFA.Service/UtilityHelper/ParseComplexParameter.cs:1011` | `DCU_COMM_PARAM.DEVICE_TYPE` | DCU 通讯参数 |
| `HesTaskGenerateService/DB.Dal/H_TASK_RUNNING_DAL.cs:348-561` | `COLLECT_DATA_TYPE` | 定时任务生成时过滤可采集类型 |
| `HesTaskGenerateService/IService/RepairTask/TaskCreateAbstruct.cs:1974` | `DCU_ASYNC_REPAIR` | 补采任务版本检查 |
| `KAIFA.Cache/MemoryCacheCenter.cs:31` | 全部 | 内存缓存，`GetMemCache<C_AR_MODEL_CONFIG>()` |
| `KAIFA.DB.DAL/C_AR_MODEL_CONFIG_DAL.cs` | 全部 | DAL 层查询 |
