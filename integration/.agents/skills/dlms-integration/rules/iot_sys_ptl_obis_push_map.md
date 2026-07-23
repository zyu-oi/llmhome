# iot_sys_ptl_obis_push_map 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 生成设备 Push 数据业务映射表 `iot_sys_ptl_obis_push_map` 的数据。
> 字段定义、四种配置模式详解、`business_type` 完整类名清单、XML 模板语法，**一律以 `references/PushObisMapGuide.md` 为唯一权威来源**，本文档不重复摘抄，只定义"怎么判断要不要配、配哪种模式、怎么问、怎么生成"。

---

## 一、这张表和之前几张的关键区别

1. **不是所有设备都要配这张表**——纯任务采集、没有 Push 能力的设备直接跳过整张表（见 `PushObisMapGuide.md` 第 10.1 节）。第一步就要判断"这个设备需不需要配"，而不是默认都配。
2. **配置模式由报文格式决定**，不是随便选：报文第 1 项是标准 OctetString（DLMS 电表）走模式 A，是 Array（Canna 水气表）走模式 B，是非标准协议（OMS/SZDN/RTU）走模式 C，需要 XML 模板。三选一，选错了功能会解析失败或者走错路径。
3. **模式 C 的 XML 模板没法凭空生成**——这是这张表最难的部分，需要真实的 Push 报文结构信息（类似 `iot_sys_ptl_profile` 遇到的"曲线数据源不固定"问题），处理方式见第四节 4.3。
4. **有一个已知的生产 bug 必须主动规避**：`business_type` 是反射类名，区分大小写，写错不报错、只是静默不解析。文档里明确提到生产环境出现过 `PushLastgasp`（应为 `PushLastGasp`）这种错误配置，生成前必须对照 `PushObisMapGuide.md` 第 5 节的完整类名表逐个核对拼写。

---

## 二、字段清单

主键（建议唯一键）：`(obis, model_code)`（详见 `PushObisMapGuide.md` 第 1 节）

| 字段 | 来源 |
|---|---|
| `obis` | 标准 OBIS / 短数字 tag / `SubDeviceTemplate` 标识，按选定模式确定，见第四节 |
| `model_code` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `business_type` | 模式 A 必填，从 `PushObisMapGuide.md` 第 5 节类名表里选，**逐字符核对大小写**；模式 B/D 留空 |
| `topic` | 模式 B/C 使用，模式 A 通常留空（业务类内部自行决定推送目标） |
| `template` | 模式 C/D 必填的 XML 解析模板，见第四节 4.3 |
| `business_identifier` | 写入推送 JSON 的 `header.businessType`，模式 B/C 建议填 |

---

## 三、第一步：判断这个设备要不要配、配哪种模式

不能默认配置，也不能默认跳过，得先判断。用一次 `request_user_input`（4 选项，刚好在上限内）：

```
这次集成的设备，Push 数据情况是：
1. DLMS 电表标准 Push（报文第1项是标准 OctetString）→ 模式 A
2. Canna 格式水气表 Push（报文第1项是 Array，自带配置）→ 模式 B
3. 非标准协议（OMS/SZDN/RTU等，报文第1项是短数字 tag）→ 模式 C，需要 XML 模板
4. 这个设备没有 Push 能力 / 只做任务采集 → 跳过这张表
```

判断依据可以参考已知的 `manufacturer`/`device_type`/协议类型（`iot_sys_model_config` 步骤里问过的 `DEV_PROTOCOL_TYPE`）来预判默认选项（比如协议类型选了 DLMS 且是电表 → 大概率模式 A），但**还是要让用户确认**，不能替用户直接决定，因为同样是 DLMS 也可能走 Canna 格式。

---

## 四、各模式生成逻辑

**通用原则（和 `iot_sys_model_config` 一致）**：只要某个配置项的值本身比较复杂（JSON/XML/多条固定模板），必须**单独一步确认，展示真实值，不能只说"用模式A"这种标签**。用户要看到实际会写进库的内容才能判断对不对，标签不能替代内容。

### 4.1 模式 A：DLMS 电表标准 Push

先把 `PushObisMapGuide.md` 第 10.3 节的 5 条固定配置**完整列出来**（`obis` + `business_type` 实际值，不是"套用模板"这种描述）：

```
PushConnectivity（0.0.25.9.0.255）
PushEventAlarm（0.4.25.9.0.255）
PushLastGasp（0.5.25.9.0.255）  ← 注意大小写，不是 PushLastgasp
AlphabetRegisterProcess（0.9.25.9.0.255）
CompressDataParse（0.53~0.57.25.9.0.255，5条）
```

单独用一步问："这份标准配置直接用，还是需要调整？"（`request_user_input`：`直接使用` / `需要调整`）。选"需要调整"，再具体问要改哪几条。

如果设备是 DCU（挂在 DCU 下，或者本身就是 DCU），额外问一次要不要加上 `DcuSubDeviceRegister`（0.51.25.9.0.255）和拓扑类（`DcuPushTopologyInfo` 及其变体，按通信方式选 HPLC/WISUN/RS485/PrimePLC/G3，见第 5 节表格）。不是 DCU 场景就不问，不强行展开。

### 4.2 模式 B：Canna 水气表 Push

同样先把 `PushObisMapGuide.md` 第 10.4 节的固定 4/5 条配置（`Connectivity`/`Interval_1`/`Interval_2`/`Interval_3`/`Alarm`，obis 分别是 `0.0`~`0.4.25.9.0.255`）**完整列出来**（含 `topic` 的真实值 `wms-data-iot-json-push`），单独一步问"直接使用还是需要调整"，不要只说"套用模式B模板"。

### 4.3 模式 C：非标准协议，需要 XML 模板

**直接让集成人员提供完整的 XML 模板**——会走模式 C 的通常是熟悉协议报文结构的人（OMS/SZDN/RTU 这类非标准设备本来就需要懂协议的人来对接），没必要让 Codex 反过来猜报文结构，猜错的成本（模板项数不匹配、`ParseDataType` 用错）比直接问人工要来得高。流程简化成：

1. 展示 `PushObisMapGuide.md` 第 7 节的语法要点 + 一个示例，给集成人员参考格式：
   ```xml
   <Structure>
     <OctetString KeyName="tag" ParseDataType="intNum"/>
     <OctetString KeyName="devId" ParseDataType="ascii"/>
     <Array KeyName="dataList">
       <Structure KeyName="dataObject">
         <OctetString KeyName="9300" ParseDataType="time_data"/>
         <DoubleLongUnsigned KeyName="FORVO" Scalar="-3"/>
       </Structure>
     </Array>
   </Structure>
   ```
   请集成人员按这个格式直接提供完整 XML（可以是贴文本，也可以是文件路径，按 `input/<manufacturer>/` 惯例）。

2. 拿到 XML 后，Codex 做**语法校验**，不重新猜测字段含义：
   - 元素名是否都在 `PushObisMapGuide.md` §7.2 的合法列表里（`Structure`/`Array`/`OctetString`/`Long`/`LongUnsigned`/`DoubleLongUnsigned`/`DoubleLong`/`Integer`/`Unsigned`/`Enum`/`Float32`/`Boolean`/`DateTime`/`VisibleString`/`BitString`）
   - `ParseDataType` 用到的值是否都在 §7.4 的枚举里（`time_data`/`time_data_cp32`/`ascii`/`obis`/`intNum`/`timespan`/`signature`/`profile`/`bytes`/`reverse`/`integerCombine`）
   - 有 `BytesTemplate` 引用的字段，提醒"这需要额外配一条 `SubDeviceTemplate` 记录（模式 D），你是否已经准备了对应的字节串解析模板？"
   - 校验有问题就直接指出具体哪一行、哪个属性不对，让集成人员自己改，不要 Codex 代为猜测修正。

3. 补齐外层字段（这几个还是要问，XML 本身不包含）：`obis`（Push Setup OBIS 或短数字 tag）、`business_type`（固定是 `ParseToJsonByTemplate` 或 `ParseToJsonByTemplateForRTU`，问是哪个）、`topic`、`business_identifier`。

4. 生成 SQL 时把 XML 原样嵌入 `template` 字段（注意 SQL 转义，单引号要处理），**提醒集成人员自己确认一遍模板根元素子项数和实际 Push 数据项数一致**——这一点 Codex 没有真实报文可以校验，只能提醒，不能替用户保证。

如果集成人员表示"这个我也没有，不知道怎么写"，那再退回到问要不要跳过这张表，不要勉强代写。

### 4.4 用户自定义扩展：模板/模式覆盖不到的额外行

不管走的是模式 A/B/C 哪一种，处理完之后**必须**问一句：

```
除了以上配置，还有没有其他需要额外添加的 (obis, business_type/template) 记录？
```

用 `request_user_input`（2 选项）：`没有，到此为止` / `有，我要补充`。

选"有"，进入逐项收集循环，每一轮一次问一个字段：
1. `obis`（标准 OBIS / 短数字 tag / `SubDeviceTemplate` 标识）
2. `business_type`（如果非空，提醒会在第五节核对拼写）
3. `topic` / `template` / `business_identifier`（按这条记录实际用得上哪些来问，不要把用不上的也问一遍）

收完一条问"还要继续加吗"，用户说够了才结束循环，收集到的记录并入最终生成的 SQL。

---

## 五、生成前必须核对 business_type 拼写

不管哪种模式，只要 `business_type` 非空，生成 SQL 前**逐字符对照 `PushObisMapGuide.md` 第 5 节的完整类名表**，确认大小写完全一致。如果要用的类名不在这份清单里（比如集成人员口头提了个类名，或者是从别的地方抄来的），要明确告诉用户"这个类名不在已知清单里，反射可能失败导致静默不解析"，不能假装它是有效的，让用户确认这是不是真实存在的类名。

---

## 六、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行，按 `(obis, model_code)` 匹配：

```sql
DELETE FROM iot_sys_ptl_obis_push_map WHERE obis = '0.0.25.9.0.255' AND model_code = 'YOUR_MODEL';
INSERT INTO iot_sys_ptl_obis_push_map (obis, business_type, model_code) VALUES ('0.0.25.9.0.255', 'PushConnectivity', 'YOUR_MODEL');
```

生成多条时，同一个 `(obis, model_code)` 组合不能出现两次（文档明确说了代码不去重，取加载到的第一条），生成前自查一遍这批 SQL 内部有没有重复。

---

## 七、执行方式

按之前几张表的默认假设，先按**模式 B（只生成到 `output/`，不执行）**处理。**这是个假设，不是明确确认过的结论**，如果这张表实际上就是要写进当前连接的库，跟 Codex 说一声改成执行写入即可。

---

## 八、生成完之后必须提醒的事

来自 `PushObisMapGuide.md` 第 11、12 节，生成完 SQL 后必须带上：

1. **这张表在 kfccore 启动时一次性加载进内存，运行期间不会自动刷新，改完必须重启 kfccore 服务才生效。**
2. **如果是模式 A（`business_type` 非空）却顺手填了 `topic`，这个 `topic` 不会被使用**——避免用户误以为填了就有效。
3. 如果生成的是 SubDeviceTemplate（模式 D），提醒"`obis` 必须和主模板里 `BytesTemplate` 的值完全一致，且要确认用的是 Push 设备本身的 `model_code`还是（RTU 场景下）绑定子设备的 `model_code`"。

---

## 九、交互流程

1. 复用已知的 `model_code`、`manufacturer`、协议类型（不重新问）
2. `request_user_input`：判断要不要配、配哪种模式（第三节，4 选项）
3. 跳过 → 结束，不生成任何数据
4. 模式 A/B → 直接套用固定模板（第 4.1/4.2 节），展示汇总，确认后生成
5. 模式 C → 让集成人员直接提供完整 XML 模板（给示例参考格式），Codex 做语法校验、补齐外层字段（第 4.3 节），不代为猜测报文结构
6. 无论哪种模式，处理完都要问一句是否需要额外补充记录（第 4.4 节），需要就逐项收集，循环到用户说够了
7. 生成前核对 `business_type` 拼写（第五节）、核对 `(obis, model_code)` 内部不重复（第六节）
8. 写入 `output/iot_sys_ptl_obis_push_map_<model_code>_<日期>.sql`，不执行写库
9. 汇报统计信息 + 第八节的必提醒事项

---

## 十、规则确认记录

| 问题 | 结论 |
|---|---|
| 是否所有设备都要配这张表 | 不是，先用 `request_user_input` 判断要不要配、配哪种模式 |
| 模式 A/B 怎么生成 | 完整列出文档 10.3/10.4 节的真实配置内容（不是模板标签），单独一步确认直接用还是要调整 |
| 模式 C 的 XML 模板怎么来 | 直接让集成人员提供完整 XML（懂协议的人来写），Codex 只做语法校验（元素名/ParseDataType 合法性）+ 补齐外层字段，不代为猜测报文结构 |
| business_type 怎么防止拼错 | 生成前逐字符对照第 5 节完整类名表，不在清单里要明确告知风险 |
| 模板/模式覆盖不到的新记录怎么办 | 每种模式处理完都问一句是否需要额外补充，需要就逐项收集 `obis`/`business_type`/`topic`/`template`，循环直到用户说够了 |
| 是否执行写库 | 假设模式 B（只生成不执行），未经明确确认，用户可随时改成执行 |
| 生成完必须提醒什么 | 需重启 kfccore 才生效；模式 A 下 topic 不会被使用；SubDeviceTemplate 的 model_code 来源要分清楚 |
