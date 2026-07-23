# HES 数据库表结构知识库

> 数据库类型：PostgreSQL | Owner：empower_iot | 基于 `docs/tables.sql` 及业务分析生成

---

## 目录

- [HES 数据库表结构知识库](#hes-数据库表结构知识库)
  - [目录](#目录)
  - [1. iot\_ar\_device](#1-iot_ar_device)
  - [2. iot\_ar\_device\_client](#2-iot_ar_device_client)
  - [3. iot\_sys\_model](#3-iot_sys_model)
  - [4. iot\_sys\_model\_config](#4-iot_sys_model_config)
    - [已知 config\_code](#已知-config_code)
  - [5. iot\_sys\_ptl\_obis](#5-iot_sys_ptl_obis)
  - [6. iot\_sys\_ptl\_profile](#6-iot_sys_ptl_profile)
  - [7. iot\_sys\_ptl\_profile\_detail](#7-iot_sys_ptl_profile_detail)
  - [8. iot\_sys\_ptl\_profile\_event\_code](#8-iot_sys_ptl_profile_event_code)
  - [9. iot\_sys\_ptl\_profile\_wrapper](#9-iot_sys_ptl_profile_wrapper)
  - [10. iot\_sys\_ptl\_profile\_wrapper\_relation](#10-iot_sys_ptl_profile_wrapper_relation)
  - [11. iot\_sys\_ptl\_uom](#11-iot_sys_ptl_uom)
  - [12. iot\_sys\_feature\_map](#12-iot_sys_feature_map)
    - [功能点（feature\_point）](#功能点feature_point)
  - [13. iot\_sys\_ptl\_obis\_push\_map](#13-iot_sys_ptl_obis_push_map)
    - [Push业务类型（business\_type）](#push业务类型business_type)
  - [通用枚举值参考](#通用枚举值参考)
    - [设备类型](#设备类型)
    - [设备子类型](#设备子类型)
    - [连接类型](#连接类型)
    - [通信类型](#通信类型)
    - [通信模式](#通信模式)
    - [协议类型](#协议类型)
    - [FEP类型](#fep类型)
    - [IoT设备类型](#iot设备类型)
    - [注册状态](#注册状态)
    - [曲线类型](#曲线类型)
    - [协议号](#协议号)
  - [表间关系](#表间关系)

---

## 1. iot_ar_device

设备档案核心表，存储所有物联网设备的基本信息、通信参数和状态。

**主键**：device_id | **唯一索引**：device_no, comm_device_no

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| device_id | bigint | — | ✅ | 设备唯一标识，主键 |
| device_no | varchar(100) | — | ✅ | 设备编号（表号/集中器号），唯一 |
| system_title_id | varchar(100) | — | — | DLMS System Title，用于安全通信建链 |
| device_type | bigint | — | — | 设备类型，见 [设备类型](#设备类型) |
| device_sub_type | bigint | -1 | — | 设备子类型，见 [设备子类型](#设备子类型) |
| comm_device_no | varchar(100) | — | ✅ | 通信设备编号，唯一。子设备指向父设备通信地址 |
| master_device_type | bigint | — | — | 主设备的device_type |
| master_device_no | varchar(100) | — | — | 主设备编号（父设备号） |
| conn_type | bigint | 0 | — | 连接类型，见 [连接类型](#连接类型) |
| device_ip | varchar(50) | — | — | 设备IP地址 |
| device_port | bigint | — | — | 设备端口号 |
| communication_type | bigint | 6 | — | 通信模块大类，见 [通信类型](#通信类型)，默认6=G3 PLC |
| model_code | varchar(100) | — | ✅ | 型号代码，关联iot_sys_model |
| area_id | bigint | — | — | 所属区域ID |
| full_area_id | varchar(500) | — | — | 完整区域路径（如"1.2.3.4"） |
| tenant_id | varchar(20) | '123' | ✅ | 租户ID |
| online_status | smallint | 0 | — | 在线状态：0=离线，1=在线（暂不使用） |
| online_update_time | timestamp | — | — | 在线状态更新时间（暂不使用） |
| enable_status | smallint | 1 | — | 启用状态：0=禁用，1=启用。禁用后不生成/执行任务 |
| enable_update_time | timestamp | — | — | 启用状态更新时间 |
| create_time | timestamp | — | — | 创建时间 |
| create_operator_id | bigint | — | — | 创建人ID |
| create_operator_name | varchar(200) | — | — | 创建人姓名 |
| update_time | timestamp | — | — | 最后更新时间 |
| update_operator_id | bigint | — | — | 最后更新人ID |
| update_operator_name | varchar(200) | — | — | 最后更新人姓名 |
| product_code | varchar(100) | — | ✅ | 产品代码，比model_code更细粒度，关联曲线配置等 |
| sap_id | bigint | — | — | 子设备在DCU/采集器中的序号 |
| public_client_id | bigint | — | — | DLMS公共客户端编号 |
| dcu_client_id | bigint | — | — | DCU抄读子表使用的客户端编号 |
| cell_id | varchar(50) | — | — | 基站ID（GPRS设备） |
| real_communication_type | bigint | — | — | 设备实际通讯类型（来自Push Connectivity） |
| is_kms | smallint | 0 | — | 0=密钥存DB，1=密钥存KMS |
| communication_attr | varchar(100) | — | — | DCU子表档案的通讯参数 |
| dev_upid | varchar(100) | — | — | DCU子表档案的Logical Link Server Address |
| dev_enable | bigint | — | — | DCU子表档案参数：0=禁用，1=启用，129=重点用户 |
| is_fc_cache | smallint | 0 | — | 0=不缓存Frame Counter，1=缓存 |
| is_sap_conn | smallint | 0 | — | 0=非DCU预连接模式，1=是 |
| is_dcu_package_conn | smallint | 0 | — | 0=非DCU应用层透传模式，1=是 |
| is_hand_shake | smallint | 0 | — | 0=应用层连接不握手，1=握手 |
| protocol_type | varchar(32) | 'DLMS' | ✅ | 协议类型，见 [协议类型](#协议类型) |
| fep_type | bigint | 0 | ✅ | FEP网关类型，见 [FEP类型](#fep类型) |
| iot_device_type | bigint | 1 | - | IoT设备角色，见 [IoT设备类型](#iot设备类型) |
| dev_status | bigint | 0 | — | 注册状态，见 [注册状态](#注册状态)。HES 注册流程使用 0→3→4 |
| dev_status_update_time | timestamp | — | — | 注册状态更新时间 |
| net_mode | varchar(32) | — | — | 网络模式：TCP / UDP / MQTT / HTTP / INVALID |
| communication_mode | smallint | 1 | ✅ | 通信模式，见 [通信模式](#通信模式) |

---

## 2. iot_ar_device_client

设备客户端安全配置表。每个设备可配置多个DLMS客户端，各有独立密钥和安全参数。

**主键**：(device_no, device_type, client_id)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| device_no | varchar(100) | — | ✅ | 设备编号 |
| device_type | integer | — | ✅ | 设备类型（同iot_ar_device.device_type） |
| client_id | integer | — | ✅ | DLMS客户端ID（如1=public, 16=管理） |
| client_name | varchar(50) | — | — | 客户端名称 |
| application_context_names | integer | — | — | 应用上下文：1=LN无加密，3=LN有加密 |
| plaintext_security_control | integer | — | — | 明文安全控制 |
| security_policy | integer | — | — | 安全策略：0=无加密，1=认证，2=加密，3=认证+加密 |
| auth_id | integer | — | — | 认证级别：0=Lowest，1=Low，2=High，3=MD5，4=SHA-1，5=GMAC |
| security_suite | integer | — | — | 安全套件 |
| hls_password | varchar(200) | — | — | HLS密钥（High Level Security） |
| global_unicast_ekey | varchar(200) | — | — | 全局单播加密密钥（EK） |
| global_broadcast_ekey | varchar(200) | — | — | 广播密码（BKEY） |
| authentication_key | varchar(200) | — | — | 认证密钥（AK） |
| master_key | varchar(200) | — | — | 主密钥 |
| is_default | integer | — | — | 是否默认客户端：1=默认。加载档案时优先取默认 |
| enable_invocation_counter | integer | — | — | 是否启用调用计数器 |
| security_protection_type | integer | 0 | ✅ | 安全保护类型 |
| general_signing | bigint | 0 | — | 数据签名标识 |
| lls_password | varchar(200) | — | — | LLS密钥（Low Level Security） |
| lls_password_id | varchar(50) | — | — | LLS密钥的KMS ID |
| global_unicast_ekey_id | varchar(50) | — | — | 单播密钥的KMS ID |
| global_broadcast_ekey_id | varchar(50) | — | — | 广播密钥的KMS ID |
| authentication_key_id | varchar(50) | — | — | 认证密钥的KMS ID |
| master_key_id | varchar(50) | — | — | 主密钥的KMS ID |
| hls_password_id | varchar(50) | — | — | HLS密钥的KMS ID |

> `*_id` 后缀字段：当 iot_ar_device.is_kms=1 时，DB中存的是KMS密钥ID而非密钥本身。

---

## 3. iot_sys_model

设备型号表，定义设备型号基础信息。设备档案通过 model_code 关联此表。

**主键**：model_id | **唯一索引**：model_code

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| model_id | bigint | — | ✅ | 型号ID，主键 |
| manufacturer | varchar(100) | — | ✅ | 厂家名称 |
| model_code | varchar(100) | — | ✅ | 型号代码，唯一 |
| device_type | bigint | — | ✅ | 设备类型（同设备类型枚举） |
| ptl_type | varchar(100) | — | ✅ | 协议号，需要唯一，示例见 [协议号](#协议号) |
| model_desc | varchar(500) | — | — | 详细说明 |
| active_class | varchar(100) | '1' | — | 有功精度等级 |
| reactive_class | varchar(100) | '2' | — | 无功精度等级 |
| model_name | varchar(200) | — | — | 型号名称（显示用） |
| meter_class | varchar(100) | — | — | 表精度 |
| supply_voltage | bigint | — | — | 供电电压等级 |
| device_sub_type | bigint | -1 | ✅ | 设备子类型（同设备子类型枚举） |
| communication_type | bigint | — | — | 模块通信类型 |
| product_code | varchar(100) | — | ✅ | 产品代码，比model_code更细粒度，格式:ptl_type_device_type_device_sub_type |
| comm_module_type | bigint | — | — | 通讯类型小类 |
| diameter | varchar(50) | — | — | 口径（水气表） |
| flow_rate | varchar(50) | — | — | 流量（水气表） |
| picture | varchar | — | — | 设备图片 |
| module_type | numeric(2) | — | — | 模块类型 |

---

## 4. iot_sys_model_config

型号配置表，按model_code存储各类KV配置参数，通过config_code区分。

**主键**：(model_code, config_code, firm_ver)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| model_code | varchar(100) | — | ✅ | 型号代码 |
| config_code | varchar(100) | — | ✅ | 配置项名称 |
| config_value | varchar(2000) | — | — | 配置项值（JSON或纯文本） |
| description | varchar(500) | — | — | 描述 |
| firm_ver | varchar(200) | 'NULL' | ✅ | 固件版本号。'NULL'=不区分版本 |
| category_code | varchar(100) | — | — | 配置类别：APP / HES / AMI |

### 已知 config_code

| config_code | 说明 | config_value示例 |
|-------------|------|-----------------|
| CLIENT.HES_CLIENT_USE | HES加载的客户端ID列表 | `1,16` |
| CLIENT.FUNC_CLIENT | 功能与客户端映射 | `{"func":"xxx","client":"1"}` |
| CLIENT.PROTOCOL_CONFIG | push数据封装格式配置 | `{"format":["44ED234493BB234493BC23840193BB2344FD1702FD4602FD74","44EDBB224493BB224D93BB13","44EDBC224493BC224D93BC13","44ED3B44933B4D93BB13","44ED3C44933C4D93BC13","046D04933B04933C44FD1704FD17","046D04933B04933C44FD1704FD1702FD46","01FDF73144ED6A0DFD0F","046D04933B04933C44FD1704FD1702FD4601FD1F01FD1A","44ED234493BB234493BC234293BB2304FD1702FD4601FDFD380493FF05","44ED234493BB234493BC234293BB2304FD1702FD4601FDFD3804FD01","046D04933B04933C04FD1701FD1A0493FF05","046D04933B04933C04FD1701FD1A04FD01","046D04933B04FD1701FDFD3801FD1A04FF0403FD080493FF05","046D04933B04FD1701FDFD3801FD1A04FF0403FD0804FD01","44ED244493BB244493BC24840193BB2404FD1701FDFD380493FF05","44ED244493BB244493BC24840193BB2404FD1701FDFD3804FD01"]}` |
| CLIENT.PUBLIC_CLIENT_DEFAULT | 同步档案时public_client_id默认值 | `16` |
| CLIENT.DCU_CLIENT_DEFAULT | 同步档案时dcu_client_id默认值 | `1` |
| CheckedDataType | 是否需要校验捕获对象的数据类型 | `1-要校验，0-不校验` |
| HES.PROFILE_TOPIC | 曲线类型→Topic映射 | `[{"profileType":1,"topic":"hdatadaily"}]` |
| HES.FRAME_COUNTER | Frame Counter OBIS配置 | `obis表中的registerId` |
| HES.AUTOMATIC_REGISTRATION | 自动注册触发配置 | `{"pushObis":"0.0.25.9.0.255","connType":"1","commType":"88"}` |
| DEV_COMMUNICATION_SECURITY_PARAM | 设备通信安全参数 | `[{"client_id":16,"application_context_names":0,"plaintext_security_control":0,"security_policy":0,"auth_id":0,"security_suite":0,"is_default":1,"enable_invocation_counter":0,"security_protection_type":0,"general_signing":0}]`|
| DEV_COMMUNICATION_MODE | 通信模式默认值 | `1` |
| DEV_FEP_TYPE | FEP类型默认值 | `0` |
| DEV_PROTOCOL_TYPE | 协议类型默认值 | `DLMS` |
| DEV_IS_FC_CACHE | FC缓存默认值 | `0` |
| DEV_IS_SAP_CONN | SAP连接默认值 | `0` |
| DEV_IS_DCU_PACKAGE_CONN | DCU透传默认值 | `0` |
| DEV_IS_HAND_SHAKE | 握手默认值 | `0` |

---

## 5. iot_sys_ptl_obis

数据项信息表（Register表），定义DLMS协议中所有可读写的数据项。

**唯一索引**：(ptl_type, register_code, register_id)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| ptl_type | varchar(100) | — | ✅ | 协议号，关联iot_sys_model.ptl_type |
| obis | varchar(100) | — | ✅ | OBIS码（如 `1.0.1.8.0.255`） |
| class_id | bigint | — | ✅ | DLMS类ID（1=Data, 3=Register, 7=ProfileGeneric, 8=Clock等） |
| index_id | bigint | — | ✅ | DLMS属性ID（2=value, 3=scalar/unit等） |
| register_type | bigint | — | ✅ | 0=属性(attribute)，1=方法(method) |
| register_id | varchar(100) | — | ✅ | Register名称，可兼容短码或特殊含义 |
| data_type_int | bigint | — | ✅ | DLMS数据类型编号，不确定时可用-1占位 |
| name | varchar(200) | — | — | 描述/名称 |
| scalar | bigint | 0 | ✅ | 量纲/标量（10的幂次，如-3表示×0.001） |
| unit | bigint | 255 | ✅ | DLMS单位值（如30=Wh），关联iot_sys_ptl_uom.dlms_unit，无单位时取255 |
| update_time | timestamp | — | — | 更新时间 |
| parse_data_type | varchar(100) | — | — | 解析方式：`TIME_DATA`=时间，`ASCII`=可见字符，空=默认数值 |
| register_code | varchar(100) | — | ✅ | IDIS标准命名的Register |
| rw | varchar(100) | — | ✅ | 读写权限：`r`=只读，`rw`=读写，`w`=只写 |
| obis_name | varchar(200) | — | — | OBIS英文名称 |

---

## 6. iot_sys_ptl_profile

曲线配置表，定义设备支持的数据曲线类型。

**主键**：(obis, product_code, profile_id)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| product_code | varchar(100) | — | ✅ | 产品代码，iot_sys_model.product_code |
| profile_id | varchar(100) | — | ✅ | 曲线id，格式 model_code#product_code#obis|
| obis | varchar(100) | — | ✅ | 曲线OBIS |
| profile_type | bigint | — | ✅ | 曲线类型，见 [曲线类型](#曲线类型) |
| class_id | bigint | — | — | 类ID（通常7=ProfileGeneric） |
| index_id | bigint | — | — | 属性ID |
| create_time | timestamp | — | — | 生成时间 |
| data_interval | bigint | — | - | 冻结间隔时间，非日月结，事件，日冻结以外的曲线，若存在压缩曲线，需要配置。 |
| unit | varchar(100) | — | — | 冻结间隔时间的单位 |
| need_create_task | varchar(100) | '1' | ✅ | 是否允许创建任务：1=允许，0=不允许 |
| profile_name | varchar(200) | — | — | 曲线名称 |
| profile_sub_type | integer | 0 | ✅ | 曲线子类型。profile_type=3时：0=LP(负荷)，1=QP(质量) |
| func_type | integer | — | — | 功能类型：103=从本设备读取，104=从DCU读取 |

---

## 7. iot_sys_ptl_profile_detail

曲线捕获对象表，定义每条曲线中包含的具体数据项及其顺序。

**主键**：(class_id, index_id, obis, profile_id)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| profile_id | varchar(100) | — | ✅ | 曲线ID，关联iot_sys_ptl_profile.profile_id |
| obis | varchar(100) | — | ✅ | 捕获对象OBIS |
| class_id | bigint | — | ✅ | 捕获对象类ID |
| index_id | bigint | — | ✅ | 捕获对象属性ID |
| sn | bigint | — | ✅ | 顺序号，解析时从小到大排列 |

---

## 8. iot_sys_ptl_profile_event_code

事件码表，标识哪些Register属于事件解析项。

**主键**：(ptl_type, register_code)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| ptl_type | varchar(100) | — | ✅ | 协议号 |
| register_code | varchar(100) | — | ✅ | Register编码，关联iot_sys_ptl_obis.register_code |

---

## 9. iot_sys_ptl_profile_wrapper

外层OBIS曲线表，用于DCU Push场景中数据包含外层包装的情况。

**主键**：wrapper_obis_id

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| wrapper_obis_id | varchar(100) | — | ✅ | 外层曲线ID |
| wrapper_obis | varchar(100) | — | ✅ | 外层曲线OBIS |
| class_id | bigint | — | — | 外层曲线所属类 |
| profile_type | bigint | — | ✅ | 曲线类型（同曲线类型枚举） |
| product_code | varchar(100) | — | ✅ | 外层设备的PRODUCT_CODE（如DCU） |
| need_create_task | varchar(100) | '0' | ✅ | 是否允许创建任务：1=允许，0=不允许（默认不允许） |
| data_interval | bigint | — | — | 冻结间隔时间 |
| unit | varchar(100) | — | — | 冻结间隔时间的单位 |
| func_type | integer | — | — | 功能类型：103=从本设备读取，104=从DCU读取 |
| profile_sub_type | integer | 0 | ✅ | 曲线子类型 |

---

## 10. iot_sys_ptl_profile_wrapper_relation

外层曲线与实际曲线映射表，关联DCU Push的外层OBIS到实际设备曲线。

**主键**：(product_code, wrapper_obis_id)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| wrapper_obis_id | varchar(100) | — | ✅ | 外层曲线ID，关联iot_sys_ptl_profile_wrapper |
| product_code | varchar(100) | — | ✅ | 实际数据所属设备的PRODUCT_CODE（如表） |
| profile_obis | varchar(100) | — | ✅ | 实际曲线OBIS，关联iot_sys_ptl_profile |

---

## 11. iot_sys_ptl_uom

量纲显示配置表，定义DLMS单位到系统显示单位的转换。

**主键**：(dlms_unit, std_name, uom_name)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| uom_name | varchar(200) | — | ✅ | 电表返回的原始单位名 |
| std_name | varchar(200) | — | ✅ | 系统显示的标准单位名 |
| dlms_unit | bigint | — | ✅ | DLMS单位编号（如30=Wh, 33=A, 35=V） |
| conversion | numeric(18,6) | — | ✅ | 转换系数（原始值×此系数=显示值） |
| uom_desc | varchar(500) | — | — | 描述 |

---

## 12. iot_sys_feature_map

功能点映射表，将业务功能映射到DLMS Register操作序列。

**主键**：(feature_point, model_code, register_id)

> 主键约束：同一 `feature_point` + `model_code` 下，每条记录必须使用**不同的** `register_id`。多步骤操作靠 `register_index` 排序，不能把同一步骤重复存为多行；若需多步，须为每步配置独立的 `register_id`（如拉合闸后读闸状态）。

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| feature_point | varchar(200) | — | ✅ | 业务功能标识，见 [功能点](#功能点feature_point) |
| model_code | varchar(100) | — | ✅ | 型号代码 |
| register_id | varchar(100) | — | ✅ | Register ID，关联iot_sys_ptl_obis.register_id |
| param_value | varchar(2000) | — | — | 参数值 |
| description | varchar(500) | — | — | 描述 |
| register_index | bigint | 0 | ✅ | 操作顺序（多步骤时从小到大执行） |
| success_to_next | bigint | 0 | ✅ | 成功后是否继续下一步：0=停止，1=继续（用于拉合闸） |
| interval_to_next | bigint | 300 | ✅ | 步骤间隔，单位：毫秒 |
| command_type | varchar(100) | — | — | 命令方式：`GET_REQUEST`=单项，`GET_REQUESTS`=多项逐一取，`GET_WITH_LIST`=多项批量取 |
| client_id | smallint | — | — | 客户端ID |

### 功能点（feature_point）

| 值 | 说明 |
|----|------|
| fp.relayControl.relayOff.HomeControl | 拉闸 |
| fp.relayControl.relayOn.HomeControl | 合闸 |
| fp.relayControl.relayOff.ControlTask | 拉闸 |
| fp.relayControl.relayOn.ControlTask | 合闸 |
| fp.relayState.read.relayControl | 读取闸状态 |
| fp.collectorArchive.get | 读取采集器档案 |
| fp.collectorArchive.delete | 删除采集器档案 |
| fp.token.send.STS | 按STS标准下发Token |
| fp.readAngle.read.AMIHOME | 读取相位夹角 |
| fp.tariffStep.set | 设置阶梯费率 | 
| fp.tariffStep.passive.get | 读取备用阶梯费率 | 
| fp.tariffStep.active.get | 读取在用阶梯费率 | 
| fp.tariffTou.set | 设置分时费率 | 
| fp.tariffTou.active.get | 读取在用分时费率 | 
| fp.tariffTou.passive.get | 读取备用分时费率 | 
| fp.changeKey.change.GAK.XXX | 改XXX号客户端的AK |
| fp.changeKey.change.GUEK.XXX | 改XXX号客户端的EK |
| fp.changeKey.change.KEK.XXX | 改XXX号客户端的master key |
| fp.changeKey.change.LLS.XXX | 改XXX号客户端的llskey |
| fp.manualRegister.getSet.oneByOne | 定义手动注册流程 |

---

## 13. iot_sys_ptl_obis_push_map

设备PUSH数据映射表，根据Push数据的首个OBIS确定业务类型。

**唯一索引**：(obis, model_code)

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| obis | varchar(100) | — | ✅ | Push数据中的首个OBIS |
| business_type | varchar(100) | — | — | 业务类型，见 [Push业务类型](#push业务类型business_type) |
| model_code | varchar(100) | — | ✅ | 型号代码 |
| topic | varchar(100) | — | — | 推送Topic |
| template | varchar(2000) | — | — | 数据模板 |
| business_identifier | varchar(100) | — | — | 业务标识 |

### Push业务类型（business_type）

| 值 | 说明 |
|----|------|
| PushConnectivity | 长在线设备注册帧 |
| PushConnectivity_WG_TCP | TCP连接的短在线设备注册帧 |
| PushConnectivity_WG_UDP | UDP连接的短在线设备注册帧 |
| PushEventAlarm | 推送告警 |
| PushLastGasp | 推送last gasp |
| DcuSubDeviceRegister | DCU下子表注册信息上报 |
| DcuSubDeviceUpgradeStatusPush | DCU子表注册状态变更 |
| AlphabetRegisterProcess | 母表下子表注册信息上报 |
| CollectorReportDiscoverList | lorawan采集器子表注册信息上报 |
| ComplexBillParse | 曲线打包日结上报 |
| CompressDataParse | 主设备push子设备曲线 |
| DcuPushTopologyInfo | DCU推送拓扑信息（早期拓扑格式，不根据子表连接类型区分内容时） |
| DcuPushTopologyInfo_G3 | DCU推送G3子表拓扑信息 |
| DcuPushTopologyInfo_HPLC | DCU推送HPLC子表拓扑信息 |
| DcuPushTopologyInfo_PrimePLC | DCU推送Prime PLC子表拓扑信息 |
| DcuPushTopologyInfo_RS485 | DCU推送RS485子表拓扑信息 |
| DcuPushTopologyInfo_WISUN | DCU推送WISUN子表拓扑信息 |
| ParseIotProtocolPush | NMS自动注册流程使用 |
| ParseToJsonByTemplate | 按配置模板解析push数据 |
| ParseToJsonByTemplateForRTU | 按配置模板解析push数据，push的设备号是RTU，但部分数据是其唯一子设备的，需通过RTU查询其唯一子设备 |

---

## 通用枚举值参考

### 设备类型

**使用字段**：
- `iot_ar_device.device_type`
- `iot_ar_device.master_device_type`
- `iot_ar_device_client.device_type`
- `iot_sys_model.device_type`

| 值 | 说明 |
|----|------|
| -1 | 不确定 |
| 0 | 区域 |
| 1 | 电表 |
| 2 | DCU/集中器 |
| 3 | 模块 |
| 4 | 中继器/Repeater |
| 5 | Gateway |
| 6 | Lorawan Gateway |
| 7 | 采集器 |
| 8 | 水表 |
| 9 | 气表 |
| 20 | RTU设备 |
| 30 | IHD（室内显示器） |
| 31 | HUB |
| 32 | 模组 |
| 34 | 组播ID（虚拟设备） |
| 88 | 前置机FEP |
| 89 | 采集服务Core |

### 设备子类型

**使用字段**：
- `iot_ar_device.device_sub_type`
- `iot_sys_model.device_sub_type`

| 值 | 说明 |
|----|------|
| -1 | 未指定（默认） |
| 10 | 单相表(SP Meter) |
| 11 | 三相表(TP Meter) |
| 12 | 三相三线直通表 |
| 14 | CT三相表 |

### 连接类型

**使用字段**：
- `iot_ar_device.conn_type`

| 值 | 说明 |
|----|------|
| 0 | 默认 |
| 1 | TCP Server |
| 2 | FEP长在线(TCPServer) fep1.0 |
| 7 | 静态IP TCPClient |
| 8 | 组播ID（虚拟设备） |
| 9 | 激活(电话) |
| 11 | UDP Server |
| 12 | 激活动态IP上线 |
| 13 | 连接集中器 |
| 14 | 红外串口(HDLC) |
| 17 | 静态IP UDPClient |
| 28 | 连接HUB |
| 29 | 连接主表 |
| 30 | 连接Gateway |
| 31 | 连接基站 |
| 32 | 集中器模拟Gateway(UDP) |
| 33 | 连接采集器 |
| 999 | 透过DCU直接读取电表 |

### 通信类型

**使用字段**：
- `iot_ar_device.communication_type`
- `iot_ar_device.real_communication_type`
- `iot_sys_model.communication_type`

| 值 | 说明 |
|----|------|
| 0 | 不能通信 |
| 1 | HDLC(RS485) |
| 2 | TCP/IP(GPRS) |
| 3 | Zigbee |
| 4 | Lorawan |
| 5 | PRIME PLC |
| 6 | G3 PLC |
| 7 | RF_OAK3 |
| 8 | Wi-SUN |
| 32 | 以太网（DCU） |
| 33 | 电信模块WIFI（DCU） |
| 41 | Lorawan-RF（已废弃） |
| 100 | 表Push以太网 |
| 101 | 表Push WIFI4 |
| 102 | 表Push WIFI6 |
| 213 | Landis HDLC_IP |

### 通信模式

**使用字段**：
- `iot_ar_device.communication_mode`

| 值 | 说明 |
|----|------|
| 1 | 长在线（客户端电表、服务端电表） |
| 2 | 短在线（水气表） |
| 3 | 短在线，任务缓存在第三方平台(NS) |

### 协议类型

**使用字段**：
- `iot_ar_device.protocol_type`

| 值 | 说明 |
|----|------|
| DLMS | DLMS/COSEM协议（默认） |
| SZDN | 深水协议 |
| SILIAN | 厦门四联协议 |
| SIGFOX | Sigfox协议 |
| INVALID | 无效 |

### FEP类型

**使用字段**：
- `iot_ar_device.fep_type`

| 值 | 说明 |
|----|------|
| 0 | DLMS电表通用网关（默认） |
| 1 | DLMS Lorawan电表网关 |
| 2 | DLMS Landis电表网关 |
| 3 | 水气设备网关 |
| 4 | 水气Lorawan设备网关（不同的lorawan网关NS平台需配置成不同的值，往后扩展） |

### IoT设备类型

**使用字段**：
- `iot_ar_device.iot_device_type`

| 值 | 说明 |
|----|------|
| 1 | 常规设备(P2P表/水/气) |
| 2 | 网关设备(DCU/Gateway/主表) |
| 3 | 子设备(子表/Repeater) |

### 注册状态

**使用字段**：
- `iot_ar_device.dev_status`

HES 中该字段用于设备**自动注册流程**（Push Connectivity → 通讯校验任务），状态流转为 `0 → 3 → 4`。周期性/补抄任务生成时通常要求 `dev_status in (3, 4)`。

| 值 | 说明 | HES 用途 |
|----|------|----------|
| 0 | 初始状态 | 档案新建或未触发注册 |
| 3 | 注册中 | Push Connectivity 更新通讯参数后；通讯校验任务执行前 |
| 4 | 已注册 | 通讯校验任务成功后写入 |

> AMI 档案体系中还存在 1–7 等生命周期状态（待安装、待更换、报废等，见 `HesDefine.DEV_STATUS_*`），与上述 HES 注册语义不同；`iot_ar_device.dev_status` 在 HES 侧**仅使用 0/3/4**，勿与 AMI 全量枚举混用。

### 曲线类型

**使用字段**：
- `iot_sys_ptl_profile.profile_type`
- `iot_sys_ptl_profile_wrapper.profile_type`

| 值 | 说明 |
|----|------|
| 0 | 其他非抄表任务 |
| 1 | 日结数据 |
| 2 | 月结数据 |
| 3 | 负荷曲线数据 |
| 4 | 事件曲线 |
| 5 | 日冻结事件 |
| 6 | 日冻结通信数据 |
| 7 | 自定义瞬时曲线 |
| 8 | 事件告警曲线 |
| 9 | 多瞬时值组合曲线 |
| 10 | 周期读取Serial Number |
| 11 | 水气表通讯质量曲线 |
| 13 | 小时结曲线 |
| 15 | 分钟结曲线 |

### 协议号

**使用字段**：
- `iot_sys_model.ptl_type`
- `iot_sys_ptl_obis.ptl_type`
- `iot_sys_ptl_profile_event_code.ptl_type`

| 协议号 | 项目 | 说明 |
|--------|------|------|
| 04010100 | TUNA | — |
| 04010200 | AMBER | — |
| 04010A02 | TIGER_05SP | Tiger旧offline转online |
| 04010A03 | TIGER_NET_METER | Tiger双向计量 |
| 04010A04 | CAS_KAIFA_DLMS | KAIFA标准DLMS |
| 04010B00 | CETUS | — |
| 04010000 | COMMON | 通用协议，全数据库配置 |
| 04010U00 | CAMEL | Camel项目 |
| 04020100 | OCTOPUS_ITRON | — |
| 04000A04 | IVY02_COMM_DLMS | KAIFA/TE/HOLLY通用DLMS |
| 04000A05 | IVY02_COMM_DLMS_TE | 兼容TE设备 |
| 04110A04 | CAS_TE_DLMS | TE DLMS |
| 05110A06 | IVY2_CAS_DLT645 | DLT645 |
| 04130E01 | CAMEL_AEC | Camel AEC表 |
| 04140E02 | CAMEL_HEXCELL | Camel Hexcell表 |
| 05* | DLT645系列 | — |

---

## 表间关系

```
iot_sys_model
 ├─ model_code ──────→ iot_ar_device.model_code
 ├─ model_code ──────→ iot_sys_model_config.model_code
 ├─ model_code ──────→ iot_sys_feature_map.model_code
 ├─ model_code ──────→ iot_sys_ptl_obis_push_map.model_code
 └─ ptl_type ────────→ iot_sys_ptl_obis.ptl_type
                          └─ register_code ──→ iot_sys_ptl_profile_event_code.register_code

iot_ar_device
 ├─ device_no ───────→ iot_ar_device_client.device_no
 ├─ product_code ────→ iot_sys_ptl_profile.product_code
 │                       └─ profile_id ──→ iot_sys_ptl_profile_detail.profile_id
 └─ product_code ────→ iot_sys_ptl_profile_wrapper_relation.product_code
                         ├─ wrapper_obis_id ──→ iot_sys_ptl_profile_wrapper
                         └─ profile_obis ─────→ iot_sys_ptl_profile.obis

iot_sys_ptl_uom.dlms_unit ←──→ iot_sys_ptl_obis.unit
```

---

> 最后更新：2026-06-29
