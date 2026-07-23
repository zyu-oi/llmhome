# iot_sys_feature_map 功能点映射表 — 知识库

> **用途**：把上层 `featurePoint` 映射为某型号设备需要操作的一组 `register_id`、执行顺序、命令类型、参数和值显示规则。  
> **查表时机**：新增设备型号的换密、拉合闸、闸状态读取、手动注册、通用 Get/Set 功能时。

---

## 快速决策

```
集成的是哪类功能点？
├─ 换密 change key
│    → feature_point = fp.changeKey.change.{KeyType}.{ClientId}
│    → register_index 0：改密钥对象
│    → register_index 1：验证用对象（可选）
│    → client_id 在本表中生效，用于指定每一步使用哪个 DLMS client
│
├─ 继电器拉合闸
│    → feature_point = fp.relayControl.relayOn.* 或 fp.relayControl.relayOff.*
│    → register_index 0：拉/合闸动作
│    → 后续 1 个或多个步骤：读取逻辑闸/物理闸等状态
│    → success_to_next / interval_to_next 对拉合闸流程有实际影响
│
├─ 继电器状态读取
│    → feature_point = fp.relayState.read.relayControl
│    → register_id 配置一个或多个状态寄存器
│    → param_value 配置返回值到显示值的映射
│
└─ 多步骤 Get/Set/Action（如手动注册）
     → feature_point = fp.manualRegister.getSet.oneByOne
     → 按 register_index 顺序执行
     → command_type 决定 GET / SET / ACTION
     → param_value 有值时按通用 DataParam JSON 解析为下发参数
```

### 字段必填矩阵

| 模式 | feature_point | register_id | register_index | command_type | param_value | client_id |
|------|---------------|-------------|:--------------:|--------------|-------------|-----------|
| 换密 | 必填 | 必填 | 必填 | 通常空 | 通常空 | 建议填 |
| 拉合闸 | 必填 | 必填 | 必填 | 首步常用 `GET_SET_LIST` | 状态读取步骤建议填 | 通常不用本表字段 |
| 闸状态读取 | 必填 | 必填 | 必填 | 通常空 | 建议填显示映射 | 通常不用本表字段 |
| 手动注册 / 多步骤 | 必填 | 必填 | 必填 | 必填或空 | SET/ACTION 参数可填 | 可选 |

---

## 目录

1. [表结构](#1-表结构)
2. [配置匹配与缓存](#2-配置匹配与缓存)
3. [字段语义](#3-字段语义)
4. [command_type 规则](#4-command_type-规则)
5. [param_value 格式](#5-param_value-格式)
6. [典型配置模式](#6-典型配置模式)
7. [关联配置](#7-关联配置)
8. [集成步骤与示例](#8-集成步骤与示例)
9. [配置生效机制](#9-配置生效机制)
10. [常见问题排查](#10-常见问题排查)

---

## 1. 表结构

**主键**：`(feature_point, model_code, register_id)`

| 字段 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `feature_point` | varchar(200) | ✅ | 上层功能点标识。代码用它和 `model_code` 查配置 |
| `model_code` | varchar(100) | ✅ | 设备型号，须与设备档案 `model_code` 一致 |
| `register_id` | varchar(100) | ✅ | 映射到 `iot_sys_ptl_obis` / register 配置的 `REGISTER_ID`；部分 GET 步骤支持 `,,` 拼多个 |
| `param_value` | varchar(2000) | — | 参数或显示映射。不同业务格式不同，见 §5 |
| `description` | varchar(500) | — | 备注，代码不依赖 |
| `register_index` | bigint | ✅ | 步骤顺序，代码按升序执行 |
| `success_to_next` | bigint | ✅ | 成功后是否继续下一步。`0`=成功直接返回，`1`=成功继续；主要用于拉合闸 |
| `interval_to_next` | bigint | ✅ | 当前步骤后进入下一步前的等待时间，单位毫秒 |
| `command_type` | varchar(100) | — | 下发命令类型，见 §4 |
| `client_id` | smallint | — | 部分业务使用的 DLMS client。不同服务对该字段使用方式不同，见 §3.6 |

---

## 2. 配置匹配与缓存

查表入口：

- `MemoryCacheCenter.GetFeatureMapCacheFromModel(featurePoint, modelCode)`
- 匹配条件固定为 `FEATURE_POINT == featurePoint && MODEL_CODE == modelCode`

加载方式：

- `MemoryCacheCenter.CacheInitFromDB()` 启动时执行 `select * from iot_sys_feature_map`
- 加载结果存入 `h_ptl_feature_map_lst`

执行顺序：

- 多数业务会对查到的记录按 `REGISTER_INDEX` 升序排序
- 同一 `feature_point + model_code` 下，`register_index` 决定步骤顺序，不由 SQL 插入顺序决定

主键影响：

- 主键是 `(feature_point, model_code, register_id)`
- 同一功能点不能为同一型号重复配置同一个 `register_id`
- 如果同一功能点需要多个步骤，必须使用不同 `register_id`，并用 `register_index` 排序

---

## 3. 字段语义

### 3.1 feature_point

`feature_point` 是业务入口，现场 SQL 中主要有：

| 前缀 / 值 | 用途 | 主要代码 |
|-----------|------|----------|
| `fp.changeKey.change.*` | 换密 | `Job_CHANGE_KEY` |
| `fp.relayControl.relayOff.*` | 拉闸 | `RelayControlService` |
| `fp.relayControl.relayOn.*` | 合闸 | `RelayControlService` |
| `fp.relayState.read.relayControl` | 读取闸状态 | `GetCommonService` / 继电器相关逻辑 |
| `fp.manualRegister.getSet.oneByOne` | 手动注册多步骤 | `GetSetOneByOneService`、`Job_ReadLogicDeviceName` |

### 3.2 model_code

只按型号匹配，不按租户匹配。代码注释中明确：下端 `model_code` 可唯一标识一套设备，不需要加 `tenantId`。

### 3.3 register_id

一般必须能在 register 配置中按 `(REGISTER_ID, PTL_TYPE)` 找到唯一记录，代码会用它补全：

- `CLASS_ID`
- `INDEX_ID` / `ATTRIBUTE_ID`
- `OBIS`
- `DATA_TYPE_INT`
- `PARSE_DATA_TYPE`
- `UNIT` / `SCALAR`

特殊规则：

- `GetSetOneByOneService` 中，GET 步骤可用 `readOutputState,,readControlState` 形式一次配置多个 `register_id`
- 多 `register_id` 步骤只允许 GET，且不能带 `param_value`
- `SET` / `ACTION` 步骤不允许一个步骤配置多个 `register_id`
- `register_id = 9300` 且无 `param_value` 的 SET 步骤会被特殊处理为“设置当前时间”

### 3.4 register_index

执行顺序号，从 0 开始。现场配置中常见模式：

- `0`：第一步动作或第一项读取
- `1/2/...`：后续验证、读取状态、设置参数、推送配置等步骤

### 3.5 success_to_next / interval_to_next

`success_to_next`：

- `0`：当前步骤成功后直接返回，不继续下一步
- `1`：当前步骤成功后继续执行下一步

当前代码里它主要影响 `RelayControlService` 的拉合闸流程。`interval_to_next` 是步骤间等待毫秒数，拉合闸和多步骤 Get/Set 中会被用于 `Thread.Sleep()` 或传给 FEP 的首步等待。

### 3.6 client_id

不同业务对 `client_id` 的使用方式不同：

| 业务 | `iot_sys_feature_map.client_id` 是否直接生效 | 说明 |
|------|:--------------------------------------------:|------|
| 换密 `Job_CHANGE_KEY` | ✅ | 空或 <=0 时默认使用被修改密钥所属 client |
| `GetSetOneByOneService` | ✅ | `0` 会按未配置处理，未配置时使用默认客户端 |
| `RelayControlService` | ❌ | 实际通过 `CLIENT.FUNC_CLIENT` 按 `register_id` 查 client |
| `GetCommonService` | ❌ | 读取时通过 `CLIENT.FUNC_CLIENT` 按 `register_id` 查 client |

因此，集成时不能简单认为本表 `client_id` 对所有业务都生效。若是通用读取、继电器状态读取，应同步检查 `iot_sys_model_config` 中的 `CLIENT.FUNC_CLIENT`。

---

## 4. command_type 规则

代码中的常见值：

| command_type | 含义 | 适用场景 |
|--------------|------|----------|
| 空 | 多数场景默认 GET；拉合闸首步除外 | 简单读取、换密 |
| `GET_REQUEST` | 单项 GET | 多步骤任务 |
| `GET_REQUESTS` | 多项 GET，FEP 与设备逐项取值 | 多 register 读取 |
| `GET_WITH_LIST` | 多项 GET，FEP 批量下发 | 设备支持批量读取时 |
| `SET_REQUEST` | SET 属性 | 手动注册、设置参数 |
| `ACTION_REQUEST` | ACTION 方法 | 通用 Action |
| `GET_SET_LIST` | 继电器拉合闸特殊配置 | `RelayControlService` 首步 |

代码行为要点：

- `GetSetOneByOneService` 中，`command_type` 为空会被改成 `GET_REQUESTS`
- `GetSetOneByOneService` 使用 `StartsWith("GET")` 判断 GET，使用 `StartsWith("ACTION")` 判断 ACTION，其余非 GET/非 ACTION 会按 SET 处理
- `RelayControlService` 中，拉合闸配置首步要求 `command_type = GET_SET_LIST`

> 现场 SQL 中存在 `command_type='KAFKA_PUSH_ALARM'` 且 `register_id=''` 的记录。当前检索到的 C# 代码没有对应处理分支；在 `GetSetOneByOneService` 中空 `register_id` 会直接报配置错误。新增集成时不要直接复用该模式，除非确认有额外代码路径处理。

---

## 5. param_value 格式

`param_value` 没有全局统一结构，取决于业务类。

### 5.1 返回值显示映射（数组）

用于 `GetCommonService` 等读取后，把简单返回值映射为业务显示值。

```json
[
  {"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},
  {"dataItemType":22,"dataItemValue":"1","display":"CONNECTED"},
  {"dataItemType":22,"dataItemValue":"2","display":"READY_FOR_RECONNECTION"}
]
```

适用示例：`fp.relayState.read.relayControl`

限制：

- 当前显示映射只支持简单类型
- 不支持 Array / Structure 这类复杂类型的返回值匹配显示

### 5.2 继电器控制状态映射（对象）

用于拉合闸后读取闸状态，结构为：

```json
{
  "displayParse": [
    {"dataItemType":3,"dataItemValue":"false","display":"DISCONNECTED"},
    {"dataItemType":3,"dataItemValue":"true","display":"CONNECTED"}
  ]
}
```

还支持失败后继续读状态的错误码配置：

```json
{
  "errNumWhenFailToNext": [3250, 4250],
  "displayParse": [
    {"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"}
  ]
}
```

布尔值会做兼容：配置 `1/true` 都按 `true` 比较，`0/false` 都按 `false` 比较。返回给上层时，显示值会转成大写。

### 5.3 下发参数（DataParam 数组）

`GetSetOneByOneService` 中，`param_value` 有值时会调用 `ParseComplexParameter.ParseInParam(..., mustNeedRegOrFeature=false)` 解析。

现场示例：

```json
[
  {
    "parameter": {
      "dataItemType": 22,
      "dataItemValue": "4"
    }
  }
]
```

复杂结构示例：

```json
[
  {
    "parameter": {
      "dataItemType": 2,
      "dataItemValue": [
        {"dataItemType":22,"dataItemValue":"0"},
        {"dataItemType":9,"dataItemValue":"${fp.manualRegister.serverAddr.octetString}"},
        {"dataItemType":22,"dataItemValue":"0"}
      ]
    }
  }
]
```

注意：当前检索到的代码中没有看到对 `${fp.manualRegister.serverAddr.octetString}` 这类占位符的替换逻辑。若使用这类值，需要确认上游在写入任务参数前已替换，或补充对应处理。

---

## 6. 典型配置模式

### 6.1 换密：fp.changeKey.change.{KeyType}.{ClientId}

命名规则来自 `Job_CHANGE_KEY`：

```
fp.changeKey.change.{DLMSType}.{ClientId}
```

现场常见 `KeyType`：

| KeyType | 含义（按现场命名） | 示例 |
|---------|--------------------|------|
| `GAK` | Global Authentication Key | `fp.changeKey.change.GAK.48` |
| `GUEK` | Global Unicast Encryption Key | `fp.changeKey.change.GUEK.48` |
| `GBEK` | Global Broadcast Encryption Key | `fp.changeKey.change.GBEK.48` |
| `KEK` | Key Encryption Key | `fp.changeKey.change.KEK.48` |
| `LLS` | LLS Key | `fp.changeKey.change.LLS.48` |

配置规则：

- 最多 2 条记录。超过 2 条时，代码判定配置错误
- 1 条记录：只执行改密钥
- 2 条记录：先改密钥，再验证连接/读取标识
- `register_index` 决定顺序
- `client_id` 指定当前步骤使用哪个 client；未配置或 <=0 时使用被修改密钥所属 client

现场模式：

```sql
-- register_index=0：操作 Security Setup / Association LN 的 change_key
('fp.changeKey.change.GAK.48', 'MA309M', '64_0.0.43.0.3.255_1_2', null, ..., 0, ..., 48)

-- register_index=1：用目标 client 验证读取
('fp.changeKey.change.GAK.48', 'MA309M', 'E-Meter Serail number', null, ..., 1, ..., 48)
```

若没有配置对应 `feature_point + model_code`，换密代码会使用默认步骤：根据密钥类型选择默认 change_key register，再读取 `0.0.96.1.0.255` 做验证。

### 6.2 继电器拉合闸：fp.relayControl.relayOn / relayOff

现场有两类业务来源后缀：

- `ControlTask`
- `HomeControl`

两步示例：拉闸 + 读逻辑闸状态

```sql
-- 第 0 步：拉闸，成功后继续读状态，等待 2000ms
('fp.relayControl.relayOff.ControlTask', 'MA309M', 'standardRelayOff', '', '', 0, 1, 2000, 'GET_SET_LIST', 0)

-- 第 1 步：读逻辑闸状态
('fp.relayControl.relayOff.ControlTask', 'MA309M', 'readControlState',
 '{"displayParse":[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"}]}',
 '', 1, 0, 300, '', 0)
```

三步示例：拉闸 + 读逻辑闸状态 + 读物理输出状态

```sql
-- 第 0 步：拉闸
('fp.relayControl.relayOff.ControlTask', 'MA309MH4LSA', 'standardRelayOff', '', '', 0, 1, 300, 'GET_SET_LIST', 0)

-- 第 1 步：读逻辑闸状态
('fp.relayControl.relayOff.ControlTask', 'MA309MH4LSA', 'readControlState',
 '{"displayParse":[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},{"dataItemType":22,"dataItemValue":"1","display":"CONNECTED"},{"dataItemType":22,"dataItemValue":"2","display":"READY_FOR_RECONNECTION"}]}',
 '', 1, 0, 300, '', 0)

-- 第 2 步：读物理输出状态
('fp.relayControl.relayOff.ControlTask', 'MA309MH4LSA', 'readOutputState',
 '{"displayParse":[{"dataItemType":3,"dataItemValue":"false","display":"DISCONNECTED"},{"dataItemType":3,"dataItemValue":"true","display":"CONNECTED"}]}',
 '', 2, 0, 300, '', 0)
```

规则：

- 首步必须是拉合闸动作，且 `command_type` 通常为 `GET_SET_LIST`
- 第 1 步及之后都作为读取项处理，可配置 1 个或多个简单读取项
- 两步常见为 `standardRelayOff/standardRelayOn` + `readControlState`
- 三步常见为 `standardRelayOff/standardRelayOn` + `readControlState` + `readOutputState`
- `success_to_next=1` 表示拉合闸成功后继续读状态
- `interval_to_next` 是拉合闸后读状态前的等待时间
- 每个状态读取步骤的 `param_value` 可分别配置 `displayParse`
- 若首步 `command_type=GET_SET_LIST`，代码会把拉/合闸和后续读取项一起打包下发；否则会先执行拉/合闸，再读取后续状态项

### 6.3 继电器状态读取：fp.relayState.read.relayControl

用于只读取继电器状态，不执行拉合闸。

现场示例：

```sql
('fp.relayState.read.relayControl', 'MA309M', 'readControlState',
 '[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},
   {"dataItemType":22,"dataItemValue":"1","display":"CONNECTED"}]',
 '', 0, 0, 0, '', 0)
```

规则：

- 可配置多个状态寄存器
- `register_index` 控制返回顺序
- `param_value` 是数组格式显示映射

### 6.4 手动注册：fp.manualRegister.getSet.oneByOne

用于多步骤读取、设置、推送注册相关参数。

现场 MA309MH4LSA 示例步骤：

| index | register_id | command_type | 作用 |
|:-----:|-------------|--------------|------|
| 0 | `1_0.0.96.1.1.255_0_2` | `GET_REQUEST` | 读取设备号 |
| 1 | `9300` | `SET_REQUEST` | 设置当前时间 |
| 2 | `70_0.0.96.3.10.255_0_4` | `SET_REQUEST` | 设置控制模式参数 |
| 3 | `readOutputState,,readControlState` | `GET_REQUEST` | 一次读取多个状态项 |
| 4~6 | `40_*.25.9.0.255_0_3` | `SET_REQUEST` | 设置 Push Setup 目标地址 |

规则：

- `register_index` 0~2 是关键前置步骤。代码中当前前三步任一步失败，会终止后续步骤并整体失败
- `register_id=9300` 且 `param_value` 为空时，代码自动生成当前时间参数
- 多个 `register_id` 用 `,,` 拼接时，只允许 GET 且不能带参数
- `param_value` 有值时必须能被 `ParseComplexParameter.ParseInParam` 解析

`Job_ReadLogicDeviceName` 还会复用这个功能点，只从其中筛选以下 `register_id` 来读取设备逻辑名：

- `1_0.0.96.1.1.255_0_2`
- `Device logical name`
- `E-Meter Serail number`

---

## 7. 关联配置

| 配置 | 关系 |
|------|------|
| `iot_sys_ptl_obis` / register 配置 | `register_id` 必须能按当前 `ptl_type` 找到唯一配置 |
| `iot_sys_model` | `model_code` 必须与设备档案一致 |
| `iot_sys_model_config` 的 `CLIENT.FUNC_CLIENT` | 部分业务按 `register_id` 决定实际 client |
| 设备客户端档案 | 指定 `client_id` 时，设备必须有对应 client 的通信安全参数 |

`CLIENT.FUNC_CLIENT` 格式：

```json
[
  {"func":"readControlState,readOutputState","client":"48"}
]
```

代码会解析成：

```
modelCode -> registerId -> clientId
```

---

## 8. 集成步骤与示例

### 8.1 配置检查清单

- [ ] 确认上层 API / Job 传入的 `featurePoint`
- [ ] 确认目标设备 `model_code`
- [ ] 确认每个 `register_id` 在当前协议 `ptl_type` 下存在且唯一
- [ ] 多步骤配置按 `register_index` 排序，且顺序符合业务流程
- [ ] `command_type` 与业务代码支持值一致
- [ ] `param_value` JSON 能被对应业务解析
- [ ] 若需要指定 client，确认当前业务使用本表 `client_id` 还是 `CLIENT.FUNC_CLIENT`
- [ ] 修改后重启相关服务或确认缓存刷新路径

### 8.2 新增换密型号

```sql
INSERT INTO iot_sys_feature_map
(feature_point, model_code, register_id, param_value, description, register_index, success_to_next, interval_to_next, command_type, client_id)
VALUES
('fp.changeKey.change.GAK.48', 'YOUR_MODEL', '64_0.0.43.0.3.255_1_2', null, '', 0, 0, 0, '', 48),
('fp.changeKey.change.GAK.48', 'YOUR_MODEL', 'E-Meter Serail number', null, '', 1, 0, 0, '', 48);
```

### 8.3 新增拉闸配置

两步配置：

```sql
INSERT INTO iot_sys_feature_map
(feature_point, model_code, register_id, param_value, description, register_index, success_to_next, interval_to_next, command_type, client_id)
VALUES
('fp.relayControl.relayOff.ControlTask', 'YOUR_MODEL', 'standardRelayOff', '', '', 0, 1, 2000, 'GET_SET_LIST', 0),
('fp.relayControl.relayOff.ControlTask', 'YOUR_MODEL', 'readControlState',
 '{"displayParse":[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},{"dataItemType":22,"dataItemValue":"1","display":"CONNECTED"},{"dataItemType":22,"dataItemValue":"2","display":"READY_FOR_RECONNECTION"}]}',
 '', 1, 0, 300, '', 0);
```

三步配置：

```sql
INSERT INTO iot_sys_feature_map
(feature_point, model_code, register_id, param_value, description, register_index, success_to_next, interval_to_next, command_type, client_id)
VALUES
('fp.relayControl.relayOff.ControlTask', 'YOUR_MODEL', 'standardRelayOff', '', '', 0, 1, 300, 'GET_SET_LIST', 0),
('fp.relayControl.relayOff.ControlTask', 'YOUR_MODEL', 'readControlState',
 '{"displayParse":[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},{"dataItemType":22,"dataItemValue":"1","display":"CONNECTED"},{"dataItemType":22,"dataItemValue":"2","display":"READY_FOR_RECONNECTION"}]}',
 '', 1, 0, 300, '', 0),
('fp.relayControl.relayOff.ControlTask', 'YOUR_MODEL', 'readOutputState',
 '{"displayParse":[{"dataItemType":3,"dataItemValue":"false","display":"DISCONNECTED"},{"dataItemType":3,"dataItemValue":"true","display":"CONNECTED"}]}',
 '', 2, 0, 300, '', 0);
```

### 8.4 新增手动注册配置

```sql
INSERT INTO iot_sys_feature_map
(feature_point, model_code, register_id, param_value, description, register_index, success_to_next, interval_to_next, command_type, client_id)
VALUES
('fp.manualRegister.getSet.oneByOne', 'YOUR_MODEL', '1_0.0.96.1.1.255_0_2', '', '', 0, 1, 1000, 'GET_REQUEST', null),
('fp.manualRegister.getSet.oneByOne', 'YOUR_MODEL', '9300', '', '', 1, 1, 1000, 'SET_REQUEST', null),
('fp.manualRegister.getSet.oneByOne', 'YOUR_MODEL', 'readOutputState,,readControlState', '', '', 2, 1, 1000, 'GET_REQUEST', null);
```

---

## 9. 配置生效机制

`iot_sys_feature_map` 在 `MemoryCacheCenter.CacheInitFromDB()` 中通过 `H_PTL_FEATURE_MAP_CACHE_DAL.GetAllModel()` 加载：

```sql
select * from iot_sys_feature_map
```

代码没有看到针对本表的独立定时刷新逻辑。修改本表后，建议重启使用该缓存的服务，或确认当前部署是否有触发 `MemoryCacheCenter` 重新初始化的机制。

---

## 10. 常见问题排查

| 现象 | 代码层原因 | 解决方案 |
|------|------------|----------|
| 提示 `featurePoint [...] does not configured` | 按 `(feature_point, model_code)` 未查到记录 | 核对功能点字符串和设备 `model_code` |
| 提示 `register id has not been configured` | `register_id` 在当前 `ptl_type` 下无 register 配置 | 补充 register / OBIS 配置 |
| 提示 `register id has N configurations` | 同一 `register_id + ptl_type` 命中多条 | 清理重复 register 配置 |
| 多步骤顺序不符合预期 | `register_index` 配置错误 | 按业务流程重排 `register_index` |
| SET 步骤配置多个 register 后失败 | `GetSetOneByOneService` 不允许 SET 多 register | 拆成多个步骤 |
| GET 多 register 且带参数后失败 | 多 register GET 不允许 `param_value` | 去掉参数或拆步骤 |
| 拉合闸后未读状态项 | 首步 `success_to_next` 不是 1，或未配置后续读取步骤，或失败错误码未允许继续 | 设置 `success_to_next=1`；按需配置 `readControlState`、`readOutputState` 等后续步骤；必要时配置 `errNumWhenFailToNext` |
| 状态显示值不符合预期 | `param_value.displayParse` 未匹配返回值 | 检查 `dataItemType` / `dataItemValue` |
| client_id 配了但未生效 | 当前业务不读本表 `client_id` | 检查 `CLIENT.FUNC_CLIENT` 或对应业务代码 |
| `KAFKA_PUSH_ALARM` 配置执行失败 | 当前代码未见处理分支，且空 `register_id` 会被判错 | 不直接复用；先确认实际业务代码路径 |
