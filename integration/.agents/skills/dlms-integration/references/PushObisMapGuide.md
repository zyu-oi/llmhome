# iot_sys_ptl_obis_push_map 设备 Push 数据业务映射表 — 知识库

> **用途**：配置设备 Push 数据的路由与解析方式。  
> **查表时机**：设备新增 Push 能力、Push 数据未按预期解析或推送时。

---

## 快速决策

```
Push 报文第 1 项类型？
├─ Array（自带 obis/class/index 配置列表）
│    → 路径 B：ParseToJsonByPushConfig
│    → 本表配置：business_type 留空，填 topic + business_identifier
│    → 查表键：Push Setup OBIS + 设备档案 model_code
│    → 依赖 iot_sys_ptl_obis 解析各 register
│
└─ OctetString（6 字节标准 OBIS 或短数字 tag）
     → 路径 A：标准 Push 解析
     → business_type 非空 → 加载对应业务类处理
     → business_type 为空或未配置 → ParseProfile 默认曲线解析（不使用本表 topic）

补充：SubDeviceTemplate 不是入口分流路径。它只在 XML 模板解析过程中，
字段配置 ParseDataType="bytes" 且设置 BytesTemplate 时被二次查表引用。
```

### 字段必填矩阵

| 模式 | 适用路径 | business_type | topic | template | business_identifier |
|------|---------|:-------------:|:-----:|:--------:|:-------------------:|
| A 指定业务类 | 路径 A | ✅ 必填 | 通常空 | 通常空 | 通常空 |
| B PushConfig 推送 | 路径 B | 留空 | ✅ 必填 | 空 | 建议填 |
| C XML 模板解析 | 路径 A | `ParseToJsonByTemplate` 或 `ParseToJsonByTemplateForRTU` | 建议填 | ✅ 必填 | 建议填 |
| D 字节串子模板 | 模式 C 内部引用 | 留空 | 空 | ✅ 必填 | 空 |

---

## 目录

1. [表结构](#1-表结构)
2. [Push 数据处理路径](#2-push-数据处理路径)
3. [配置匹配规则](#3-配置匹配规则)
4. [四种配置模式](#4-四种配置模式)
5. [business_type 完整列表](#5-business_type-完整列表)
6. [OBIS 标准值参考](#6-obis-标准值参考)
7. [ParseToJsonByTemplate 的 template（XML 模板）详解](#7-parsetojsonbytemplate-的-templatexml-模板详解)
8. [SubDeviceTemplate 子模板机制](#8-subdevicetemplate-子模板机制)
9. [关联表与输出格式](#9-关联表与输出格式)
10. [集成步骤与示例](#10-集成步骤与示例)
11. [配置生效机制](#11-配置生效机制)
12. [常见问题排查](#12-常见问题排查)

---

## 1. 表结构

**建议唯一键**：`(obis, model_code)`。代码按这两个字段作为匹配键；若数据库中存在重复配置，当前实现会取加载后的第一条。

| 字段 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `obis` | varchar(100) | ✅ | 查表键。标准 6 段 OBIS（如 `0.0.25.9.0.255`）、短数字 tag（如 `21948`）、或子模板标识（如 `SubDeviceTemplate`） |
| `model_code` | varchar(100) | ✅ | 设备型号，须与设备档案 `model_code` 一致 |
| `business_type` | varchar(100) | — | 业务类名，对应 `KAIFA.DMBLL` 命名空间下的类名（见 §5）。为空时路径 A 走 ParseProfile；路径 B 仅使用 topic/business_identifier |
| `topic` | varchar(100) | — | Kafka Topic。路径 B/C 推送时使用；路径 A 业务类通常内部自行决定推送目标 |
| `template` | varchar(2000) | — | XML 解析模板。模式 C/D 必填 |
| `business_identifier` | varchar(100) | — | 写入 JSON `header.businessType`，供下游区分数据来源 |

---

## 2. Push 数据处理路径

设备 Push 数据经 FEP 进入 Core 的 `ProcessClassEmpower.Process()`，按报文第 1 项类型分两类入口路径：

### 路径 A：标准 Push（第 1 项为 OctetString）

**报文结构**：`[Push Setup OBIS/tag, 逻辑设备号, 子 OBIS/数据项, ...]`

1. 提取第 1 项：6 字节 → 标准 OBIS 字符串；非 6 字节 → 十六进制转十进制 tag（OMS/SZDN 等）
2. 查设备档案，取得 `model_code`
3. 查本表 `(obis, model_code)`
4. **未配置或 `business_type` 为空** → `ParseProfile()` 默认曲线解析，Topic 来自曲线/捕获配置，**不读本表 topic**
5. **`business_type` 非空** → `BusinessFactory` 反射实例化 `KAIFA.DMBLL.{business_type}` 并调用 `Invoke()`，传入 topic/template/business_identifier

### 路径 B：自带配置 Push（第 1 项为 Array）

**报文结构**：第 1 项 Array 含各数据项的 class_id/OBIS/index 配置，后续项为实际数据。最初为 Canna 水气表设计。

1. 从配置 Array 第 1 项取得 **Push Setup OBIS**
2. 查本表 `(pushSetupObis, model_code)`，取得 topic / business_identifier（**不使用 business_type**）
3. 非曲线项（class_id≠7 或 index_id≠2）按 `iot_sys_ptl_obis` 解析为 `{registerId: value}`
4. 曲线项（class_id=7, index_id=2）走 `Task5.ParseBillingItem`，推送到曲线配置中的 Topic
5. **推送条件**（三者同时满足）：本表有配置 + 非曲线数据 `dataJson` 非空 + topic 非空 → 封装 JSON 推 Kafka

### 补充机制：字节串子模板（SubDeviceTemplate）

在模式 C 的主模板中，某字段 `ParseDataType="bytes"` 且 `BytesTemplate="SubDeviceTemplate"` 时，按 `(BytesTemplate值, model_code)` 查本表取 template，对十六进制字节串按 ByteLen 逐字段解析。详见 §8。

---

## 3. 配置匹配规则

查表方法：`MemoryCapture.GetPushObisMapBusiness(obis, modelCode, ...)`

| 设备档案 model_code | 匹配条件 |
|--------------------|---------|
| 非空 | `obis` **且** `model_code` 同时相等 |
| 空 | 仅按 `obis` 匹配 |

- 多条命中时取第一条（DB 加载顺序 `ORDER BY obis, model_code`）
- 代码未在内存层去重，建议数据库侧保证 `(obis, model_code)` 不重复

**business_type 反射规则**：`BusinessFactory` 创建 `KAIFA.DMBLL.{business_type}` 实例，类名须**完全一致**（区分大小写）。拼写错误时实例为 null，记录错误日志，本条数据不会按业务类解析，**不会**回退到 ParseProfile。

> ⚠️ 生产 SQL 中存在 `PushLastgasp` 写法，但代码类名为 `PushLastGasp`，该配置会导致反射失败。应使用 `PushLastGasp`。

---

## 4. 四种配置模式

### 模式 A：指定业务处理类

`business_type` 非空，由业务类内部完成解析与推送（通常 topic/template 为空）。

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code)
VALUES ('0.0.25.9.0.255', 'PushConnectivity', 'YOUR_MODEL');
```

**典型场景**：DLMS 电表连接、告警、最后喘息、压缩数据、DCU 拓扑/注册

### 模式 B：PushConfig 路径 + 指定 Topic

`business_type` 留空，`topic` 必填。仅对**路径 B**（报文第 1 项为 Array）生效。

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code, topic, business_identifier)
VALUES ('0.4.25.9.0.255', null, 'MA408_03', 'wms-data-iot-json-push', 'Alarm');
```

**典型场景**：MA408_03、MA408_02、RU66L_03 等 Canna 格式水气表

> 注意：若在路径 A 报文上配置 `business_type=null` 但填了 topic，topic **不会被使用**，仍会走 ParseProfile。

### 模式 C：XML 模板解析

`business_type = 'ParseToJsonByTemplate'` 或 `'ParseToJsonByTemplateForRTU'`，`template` 必填。

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code, topic, template, business_identifier)
VALUES ('21948', 'ParseToJsonByTemplate', 'JADE_MBus', 'wms-data-iot-json-push',
 e'<Structure>...</Structure>', 'MBusWater_DailyVolume');
```

**典型场景**：JADE_MBus、JADE_58_NB、RU66L、SZDN、6200s2 等非标准 DLMS 设备

- `template` 必填；`topic` 可选（无 topic 时解析但不推 Kafka）
- 模板根元素子项数须等于 `CCosemBillingProfile2.valueList` 项数

### 模式 D：SubDeviceTemplate 子模板

`obis` 设为 BytesTemplate 引用名（通常为 `SubDeviceTemplate`），`template` 存字节串解析 XML。它不是独立入口路径，只在模式 C 主模板字段配置 `ParseDataType="bytes"` 时被引用。详见 §8。

---

## 5. business_type 完整列表

以下类均实现 `IBusinessClass`，位于 `KAIFA.DMBLL` 命名空间，`business_type` 填类名本身。实际加载以 `KAIFA.DMBLL.{business_type}` 能被反射创建为准。

### 设备连接状态

| business_type | 含义 | 典型 OBIS |
|---------------|------|-----------|
| `PushConnectivity` | 电表/采集器注册帧 | `0.0.25.9.0.255`, `0.131.25.9.0.255` |
| `PushConnectivity_WG_TCP` | 水气表 TCP 连接 | `1.1.25.9.0.255` |
| `PushConnectivity_WG_UDP` | 水气表 UDP 连接 | `1.1.25.9.0.255` |

### 告警与事件

| business_type | 含义 | 典型 OBIS |
|---------------|------|-----------|
| `PushEventAlarm` | 告警状态字 | `0.4.25.9.0.255` |
| `PushLastGasp` | 最后喘息（停电） | `0.5.25.9.0.255`, `0.200.25.9.0.255` |

### 设备注册

| business_type | 含义 | 典型 OBIS |
|---------------|------|-----------|
| `AlphabetRegisterProcess` | Gateway 子设备注册 | `0.9.25.9.0.255` |
| `DcuSubDeviceRegister` | DCU 子设备注册 | `0.51.25.9.0.255` |
| `CollectorReportDiscoverList` | LoRaWAN 采集器子表发现上报 | `0.2~0.10.25.9.0.255` |

### DCU 拓扑

| business_type | 含义 | 典型 OBIS |
|---------------|------|-----------|
| `DcuPushTopologyInfo` | 通用拓扑 | `0.70.25.9.0.255` |
| `DcuPushTopologyInfo_HPLC` | HPLC 拓扑 | `0.106.25.9.0.255` |
| `DcuPushTopologyInfo_WISUN` | WI-SUN 拓扑 | `0.104.25.9.0.255` |
| `DcuPushTopologyInfo_RS485` | RS485 拓扑 | — |
| `DcuPushTopologyInfo_PrimePLC` | Prime PLC 拓扑 | — |
| `DcuPushTopologyInfo_G3` | G3 拓扑 | — |
| `DcuSubDeviceUpgradeStatusPush` | DCU 子设备升级状态 | `0.71.25.9.0.255` |

### 数据解析

| business_type | 含义 |
|---------------|------|
| `CompressDataParse` | 压缩数据解析（OBIS `0.53~0.57.25.9.0.255`） |
| `ComplexBillParse` | 复杂账单解析 |
| `ParseToJsonByTemplate` | XML 模板通用解析 |
| `ParseToJsonByTemplateForRTU` | RTU 设备模板解析（支持 SubDeviceTemplate） |
| `ParseIotProtocolPush` | IoT 协议透传（register/login/notify） |
| `GeneralJsonParseInterface` | 通用 JSON 格式化解析 |

### 模式 B 配置（business_type 为空，路径 B 专用）

| business_identifier | 典型 OBIS | 典型 model_code |
|---------------------|-----------|----------------|
| `Connectivity` | `0.0.25.9.0.255` | MA408_03, MA408_02, RU66L_03 |
| `Interval_1` | `0.1.25.9.0.255` | 同上 |
| `Interval_2` | `0.2.25.9.0.255` | 同上 |
| `Interval_3` | `0.3.25.9.0.255` | 同上 |
| `Alarm` | `0.4.25.9.0.255` | 同上 |

---

## 6. OBIS 标准值参考

### 标准 OBIS（`a.b.c.d.e.f`）

| OBIS | 含义 | 常见 business_type |
|------|------|-------------------|
| `0.0.25.9.0.255` | 设备连接/上线 | PushConnectivity / 模式 B Connectivity |
| `0.1.25.9.0.255` | 区间数据 1 | ParseToJsonByTemplate / 模式 B Interval_1 |
| `0.2.25.9.0.255` | 区间数据 2 | ParseToJsonByTemplate / 模式 B Interval_2 |
| `0.3.25.9.0.255` | 区间数据 3 | 模式 B Interval_3 |
| `0.4.25.9.0.255` | 告警 | PushEventAlarm / 模式 B Alarm |
| `0.5.25.9.0.255` | 最后喘息 | PushLastGasp |
| `0.7.25.9.0.255` | 手动触发 | ParseToJsonByTemplate |
| `0.8.25.9.0.255` | 手动触发 | ParseToJsonByTemplate |
| `0.9.25.9.0.255` | 子设备注册 | AlphabetRegisterProcess |
| `0.51.25.9.0.255` | DCU 子设备注册 | DcuSubDeviceRegister |
| `0.53~0.57.25.9.0.255` | 压缩数据 | CompressDataParse |
| `0.70.25.9.0.255` | DCU 拓扑 | DcuPushTopologyInfo |
| `0.71.25.9.0.255` | DCU 子设备升级状态 | DcuSubDeviceUpgradeStatusPush |
| `0.104.25.9.0.255` | WI-SUN 拓扑 | DcuPushTopologyInfo_WISUN |
| `0.106.25.9.0.255` | HPLC 拓扑 | DcuPushTopologyInfo_HPLC |
| `0.131.25.9.0.255` | 扩展连接 | PushConnectivity |
| `0.200.25.9.0.255` | 最后喘息（扩展） | PushLastGasp |
| `1.1.25.9.0.255` | 水气表连接 | PushConnectivity_WG_TCP / _UDP |

### 非标准 OBIS（短数字 tag）

| OBIS | 含义 | business_identifier | 典型 model_code |
|------|------|---------------------|----------------|
| `135` | 固件升级结果 | MBusWater_UpgradeResult | JADE_MBus |
| `3977` | 正向分钟数据 | MBusWater_ForwardMinute | JADE_MBus |
| `13711` | 告警数据 | MBusWater_AlarmVolume | JADE_MBus |
| `18724` | 周用量 | MBusWater_WeeklyVolume | JADE_MBus |
| `20837` | 状态数据 | MBusWater_Status | JADE_MBus |
| `21948` | 日用量 | MBusWater_DailyVolume | JADE_MBus |
| `30936` | 日冻结 | MBusWater_Daily | JADE_MBus |
| `38074` | 反向分钟 | MBusWater_ReverseMinute | JADE_MBus |
| `42275` | 手动触发 | MBusWater_Manually | JADE_MBus |
| `53896` | 反向小时 | MBusWater_ReverseHourly | JADE_MBus |
| `59700` | 告警 | MBusWater_Alarm | JADE_MBus |
| `61532` | 阀门状态 | MBusWater_ValveStatusVolume | JADE_MBus |
| `64193` | 正向小时 | MBusWater_ForwardHourly | JADE_MBus |
| `1` | 登录信息 | Login | 6200s2 |
| `20` | 注册参数 | RegisterParameters | 6200s2（ParseToJsonByTemplateForRTU） |
| `2` | 实时数据 | RealTimeData | SZDN |
| `4` | 告警 | AlarmData | SZDN |
| `6` | 周期数据 | PeriodicData | SZDN |
| `7` | 密集周期 | IntensivePeriodicData | SZDN |
| `9` | 中继状态 | RelayStatusData | SZDN |
| `51` | FOTA 升级状态 | FotaUpgradeStatusData | SZDN |

---

## 7. ParseToJsonByTemplate 的 template（XML 模板）详解

当 `business_type = 'ParseToJsonByTemplate'` 或 `'ParseToJsonByTemplateForRTU'` 时使用。

### 7.1 基本结构

根元素必须为 `Structure`，子元素数须与 Push 数据项数一致。

```xml
<Structure>
  <OctetString KeyName="pushObis" ParseDataType="obis"/>
  <OctetString KeyName="devId" ParseDataType="ascii"/>
  <Array KeyName="dataList">
    <Structure KeyName="dataObject">
      <OctetString KeyName="9300" ParseDataType="time_data"/>
      <DoubleLongUnsigned KeyName="FORVO" Scalar="-3"/>
    </Structure>
  </Array>
</Structure>
```

### 7.2 XML 元素名与 COSEM 类型

| XML 元素名 | COSEM 类型 | 说明 |
|-----------|-----------|------|
| `Structure` | STRUCTURE | 嵌套结构 → JSON Object |
| `Array` | ARRAY | 数组 → JSON Array（模板自动循环） |
| `OctetString` | OctetString | 字节串 |
| `Long` / `LongUnsigned` | 16 位整数 | |
| `DoubleLongUnsigned` | 32 位无符号整数 | |
| `DoubleLong` | 32 位有符号整数 | |
| `Integer` / `Unsigned` | 8 位整数 | |
| `Enum` | 枚举 | |
| `Float32` | 32 位浮点 | |
| `Boolean` | 布尔 | |
| `DateTime` | 日期时间 | |
| `VisibleString` | 可见字符串 | |
| `BitString` | 位串 | |

### 7.3 可选属性

| 属性 | 说明 | 示例 |
|------|------|------|
| `KeyName` | JSON 输出 key，未设置则跳过 | `KeyName="FORVO"` |
| `Unit` | DLMS 单位编号（255=无单位），关联 `iot_sys_ptl_uom` | `Unit="35"` |
| `Scalar` | 量纲指数，最终值 = 原始值 × CONVERSION × 10^Scalar | `Scalar="-3"` |
| `ParseDataType` | 特殊转换规则（见 §7.4） | `ParseDataType="time_data"` |
| `ProfileId` | `ParseDataType=profile` 时的曲线配置 ID | `ProfileId="Canna12RU66NB#..."` |
| `BytesTemplate` | `ParseDataType=bytes` 时的子模板标识 | `BytesTemplate="SubDeviceTemplate"` |

### 7.4 ParseDataType 转换规则

代码枚举 `TemplateParseDataTypeEnum` 支持的值：

| 值 | 说明 | 输出格式 |
|----|------|---------|
| `time_data` | DLMS 时间字节 | `yyMMddHHmmss` |
| `time_data_cp32` | CP32 时间（4 字节） | 同上 |
| `ascii` | ASCII 字符串 | 字符串 |
| `obis` | OBIS 格式化 | `a.b.c.d.e.f` |
| `intNum` | 字节大端序转整数 | 十进制数字 |
| `timespan` | Unix 时间戳（秒） | `yyMMddHHmmss` |
| `signature` | 十六进制签名 | HEX 字符串 |
| `profile` | 曲线数据 | 按 ProfileId 解析 |
| `bytes` | 引用字节串子模板 | JSON Object |
| `reverse` | 反转字节序（SubDeviceTemplate 中与后续类型组合） | — |
| `integerCombine` | 8 字节组合 float（SubDeviceTemplate） | 浮点数字符串 |

> `reverse,timespan` 等逗号分隔组合**仅在 SubDeviceTemplate 字节串解析**（`ParseBytesToJsonByTemplate`）中支持，按顺序依次执行。
>
> `obis` 在主模板中按 6 字节 OBIS 解析。当前字节串子模板实现中 `obis` 分支存在长度判断与下标访问不一致的问题，不建议在 SubDeviceTemplate 中配置 `ParseDataType="obis"`。

### 7.5 常见模板模式

**OMS 水表（JADE_MBus）**：tag + devId + Array

**NB-IoT 水表（JADE_58_NB）**：pushObis + devId + profile Array + 独立字段

**DLMS 水表（RU66L）**：pushObis + devId + 多段 profile

**SZDN**：tag + devId + Array（可含嵌套 Array）

---

## 8. SubDeviceTemplate 子模板机制

当主模板字段为 `ParseDataType="bytes"` + `BytesTemplate="SubDeviceTemplate"` 时，按 `(obis='SubDeviceTemplate', model_code)` 查本表取 template，对十六进制字节串逐字段解析。

`model_code` 的来源取决于业务类：

- `ParseToJsonByTemplate`：使用当前 Push 设备档案的 `MODEL_CODE`
- `ParseToJsonByTemplateForRTU`：先按 RTU 设备查绑定子设备，再使用子设备的 `MODEL_CODE`

### 子模板配置

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code, topic, template, business_identifier)
VALUES ('SubDeviceTemplate', '', 'dgs1000', '', e'<Structure>
  <OctetString KeyName="9300" ParseDataType="reverse,timespan" ByteLen="4"/>
  <Long KeyName="dataLength" ByteLen="2"/>
  <Float32 KeyName="FORVO" ParseDataType="integerCombine" ByteLen="8"/>
</Structure>', null);
```

### 主模板引用

```xml
<OctetString KeyName="freezeData" ParseDataType="bytes" BytesTemplate="SubDeviceTemplate"/>
```

### ByteLen / ChildTotalLen 规则

子模板中简单数据类型叶子元素**必须**指定 `ByteLen`（从字节串读取的字节数）：

| 数据类型 | ByteLen |
|---------|:-------:|
| `Long` | 2 |
| `DoubleLongUnsigned` / `DoubleLong` / `Float32` | 4 |
| `Float32` + `integerCombine` | 8 |
| `OctetString` + `reverse,timespan` | 4 |

复杂类型规则：

- `Array` 可配置 `ByteLen` 表示子对象数量占用的字节数；必须配置 `ChildTotalLen` 表示所有子对象占用的总字节数
- `Structure` 可配置 `ByteLen`，表示结构体子项总长度字段占用的字节数；不配置时按子元素顺序直接解析

查表失败或 template 为空时，bytes 字段解析报错。

**使用 SubDeviceTemplate 的型号**：dgs1000、dn100（经 6200s2 RTU 上传）

---

## 9. 关联表与输出格式

### 关联表

| 表 | 关系 |
|----|------|
| `iot_sys_model` | `model_code` 须与设备档案一致 |
| `iot_sys_ptl_obis` | 路径 B 按 class_id/OBIS/index_id/ptl_type 查 register 配置 |
| `iot_sys_ptl_uom` | template 中 `Unit` 属性关联单位换算 |
| `iot_sys_business_push_map` + `_detail` | 部分业务类（如 PushConnectivity）内部解析字段明细，与本表独立 |

### Kafka 输出 JSON 结构

**模式 C（ParseToJsonByTemplate）**：

```json
{
  "header": {
    "businessType": "<business_identifier 或 ParseToJsonByTemplate>",
    "deviceNo": "...",
    "commDeviceNo": "...",
    "pushTime": "yyMMddHHmmss",
    "source": "push"
  },
  "data": { }
}
```

**模式 B（ParseToJsonByPushConfig）**：

```json
{
  "header": {
    "businessType": "<business_identifier 或 ParseToJsonByPushConfig>",
    "deviceNo": "...",
    "commDeviceNo": "...",
    "pushTime": "yyMMddHHmmss",
    "source": "push"
  },
  "data": { "<registerId>": "<value>", ... }
}
```

---

## 10. 集成步骤与示例

### 10.1 何时需要配置

| 设备类型 | 是否需要 | 原因 |
|---------|:--------:|------|
| DLMS 电表（长在线 Push） | ✅ | PushConnectivity、PushEventAlarm、PushLastGasp、CompressDataParse 等 |
| DLMS 水气表（Canna 格式 Push） | ✅ | 模式 B：连接/告警/区间数据 |
| OMS/SZDN/RTU 设备 | ✅ | 模式 C：ParseToJsonByTemplate + XML |
| DCU | ✅ | 子设备注册 + 拓扑 |
| 仅任务采集、无 Push | ❌ | 不主动推送 |

### 10.2 选型对照

| 报文特征 | 推荐模式 |
|---------|---------|
| 第 1 项 OctetString + 标准 DLMS | 模式 A |
| 第 1 项 Array（自带配置） | 模式 B |
| 第 1 项短数字 tag / 非标准协议 | 模式 C |
| 主模板含 bytes 字节串字段 | 模式 C + SubDeviceTemplate 子模板 |

### 10.3 示例：DLMS 电表

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.0.25.9.0.255', 'PushConnectivity', 'YOUR_MODEL');
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.4.25.9.0.255', 'PushEventAlarm', 'YOUR_MODEL');
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.5.25.9.0.255', 'PushLastGasp', 'YOUR_MODEL');
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.9.25.9.0.255', 'AlphabetRegisterProcess', 'YOUR_MODEL');
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.53.25.9.0.255', 'CompressDataParse', 'YOUR_MODEL');
-- 0.54 ~ 0.57 同理
```

### 10.4 示例：Canna 水气表（模式 B）

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code, topic, business_identifier)
VALUES ('0.0.25.9.0.255', null, 'YOUR_WATER', 'wms-data-iot-json-push', 'Connectivity');
-- Interval_1/2/3、Alarm 同理，obis 分别为 0.1~0.4.25.9.0.255
```

### 10.5 示例：OMS 水表（模式 C）

```sql
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code, topic, template, business_identifier)
VALUES ('21948', 'ParseToJsonByTemplate', 'YOUR_OMS', 'wms-data-iot-json-push',
 e'<Structure>
  <OctetString KeyName="tag" ParseDataType="intNum"/>
  <OctetString KeyName="devId" ParseDataType="ascii"/>
  <Array KeyName="dataList">
    <Structure KeyName="dataObject">
      <OctetString KeyName="9300" ParseDataType="time_data"/>
      <DoubleLongUnsigned KeyName="FORVO" Scalar="-3"/>
      <DoubleLongUnsigned KeyName="REVVO" Scalar="-3"/>
    </Structure>
  </Array>
</Structure>', 'MBusWater_DailyVolume');
```

### 10.6 配置检查清单

- [ ] `model_code` 与设备档案一致
- [ ] `(obis, model_code)` 无重复
- [ ] `business_type` 与代码类名完全一致（区分大小写）
- [ ] 模式 B 仅用于第 1 项为 Array 的报文
- [ ] 模式 C：template 子元素数 = Push 数据项数
- [ ] SubDeviceTemplate：`obis` 与 `BytesTemplate` 值一致；普通模板用 Push 设备 `model_code`，RTU 模板用绑定子设备 `model_code`
- [ ] 修改后重启 kfccore

---

## 11. 配置生效机制

本表在 **kfccore 启动时** 由 `MemoryCapture` 初始化加载到内存（`_pushObisMapList`），运行期间的定时刷新（设备曲线/捕获配置）**不会**重新加载本表。

**修改本表后须重启 kfccore 服务才能生效。**

---

## 12. 常见问题排查

| 现象 | 原因 | 解决方案 |
|------|------|----------|
| Push 走 ParseProfile 而非业务类 | 未配置 `(obis, model_code)` 或 `business_type` 为空 | 补充配置；路径 A 需填 business_type |
| 配置了 topic 但未推送到该 Topic | 报文走路径 A 且 business_type 为空 | 路径 A 不使用本表 topic；确认报文是否为 Array 格式（路径 B） |
| ParseToJsonByTemplate 报模板项数不匹配 | template 子元素数 ≠ Push 数据项数 | 调整 template |
| business_type 拼写错误后未按业务类解析 | 反射失败返回 null，仅记日志，不回退 ParseProfile | 核对类名大小写（如 `PushLastGasp`） |
| 配置已加但不生效 | 内存未重新加载 | 重启 kfccore |
| SubDeviceTemplate 未生效 | obis 或 model_code 不匹配 | 确保 obis 与 BytesTemplate 一致；RTU 场景核对子设备 model_code |
| OMS 设备 Push 未解析 | 使用了标准 OBIS 而非短数字 tag | 确认实际 Push OBIS（如 `21948` 而非 `0.x.25.9.0.255`） |
| 路径 B 有数据但未推 Kafka | topic 为空，或仅有曲线无普通参数 | 检查 topic 配置；曲线项走独立推送通道 |
