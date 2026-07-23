# iot_sys_model_config 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 生成设备型号配置表 `iot_sys_model_config` 的数据。
> 字段定义、config_code 完整清单、枚举值、安全参数模板、真实集成示例，**一律以 `references/ModelConfigGuide.md` 为唯一权威来源**，本文档不重复摘抄，只定义"怎么问、怎么派生默认值、怎么组织交互流程"。
> `references/DBKnowledgeBase.md` 仍是全库通用字段/表结构的权威来源；`ModelConfigGuide.md` 是专门针对这一张表的更细知识库，两者不冲突，各管各的范围。

---

## 一、这张表和之前几张的关键区别

1. **一次集成会产出很多行**，不是一行。`config_code` 有 30+ 种，按"必填/推荐/按需"分层，不是每种都要问。
2. **可以从已知信息派生默认值**，减少问答。`iot_sys_model` 步骤已经知道 `device_type`（电表/水表/气表）和 `manufacturer`，`ModelConfigGuide.md` 第 3.1-3.3 节的生产数据表本身就是"设备类型 → 配置值"的映射，可以直接拿来当默认建议，而不是从零问起。**默认策略是"尽量配全套"**——参照 `ModelConfigGuide.md` 第 8 节最接近的完整示例整套带出来，而不是从"必填项"抠抠搜搜往上加，因为多配几条没用到的不会出问题，少配一条却可能导致某功能静默失效（见第七节）。
3. **有个容易被忽略的运维坑**：`ModelConfigGuide.md` 第 12 节写得很清楚——这张表的配置在服务启动时一次性加载进内存，**改了不重启服务不会生效**，而且 `config_code` 是纯字符串匹配，**拼错不报错，只会静默失效**。这两条生成完 SQL 之后必须提醒用户，不能默认用户自己知道。

---

## 二、字段清单

主键：`(model_code, config_code, firm_ver)`（详见 `ModelConfigGuide.md` 第 1 节）

| 字段 | 来源 |
|---|---|
| `model_code` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `config_code` | 按第四节的分层流程逐项确定，取值范围见 `ModelConfigGuide.md` 第 7 节速查表 |
| `config_value` | 根据 `config_code` 不同，值类型也不同（数字/逗号列表/JSON/registerId），具体取值参考 `ModelConfigGuide.md` 对应小节 |
| `firm_ver` | 默认字符串 `'NULL'`（代表不区分固件版本），除非集成人员明确要按版本区分，才问具体版本号 |
| `description` | 不影响业务逻辑，但建议自动填一句人话摘要（比如"通信模式: 长在线"），不用逐条问用户 |
| `category_code` | 仅管理分类用，`HES`/`APP`/`AMI`，不影响功能，可留空，不强行问 |

---

## 三、复用已知信息，派生默认建议

`iot_sys_model` 步骤已经拿到 `device_type`、`manufacturer`。按 `ModelConfigGuide.md` 第 3.1-3.3 节生产数据的规律，可以先算出一版"建议配置"，再让用户确认，而不是从空白开始逐项问：

| 已知 `device_type` | 建议 `DEV_COMMUNICATION_MODE` | 建议 `DEV_FEP_TYPE` | 建议 `DEV_PROTOCOL_TYPE` |
|---|---|---|---|
| 电表（1） | `1`（长在线） | `0`（DLMS电表通用） | `DLMS` |
| 水表（8）/气表（9） | `2`（短在线） | `3`（水气设备FEP） | `DLMS` |
| 其他/不确定 | 无法派生，直接问 | 无法派生，直接问 | 直接问（`request_user_input` 4 选项：DLMS/OMS/SILIAN2/SZDN） |

派生出来的只是**建议默认值**，不是强制——如果集成人员的设备走 OMS/SILIAN2/SZDN 协议，或者是 LoRaWAN/Landis 网关（`DEV_FEP_TYPE=1/2`，`ModelConfigGuide.md` 里标"暂无生产案例"），要让用户能方便改，不能锁死。

---

## 四、交互流程（按实际项目分类，默认"配全套"而不是"能省则省"）

**指导原则的修正**：之前设计成"分层、能跳过就跳过"，实际不对——`config_code` 这套东西多配几条没用到的不会出问题，但少配一条可能直接导致某个功能不生效（还静默不报错，见第七节）。所以默认策略反过来：**尽量按 `ModelConfigGuide.md` 第 8 节里最接近的完整示例（示例1电表/示例2水表/示例3 OMS）整套带出来**，而不是从"必填4项"抠抠搜搜往上加。四类的划分（来自实际项目经验，比 `ModelConfigGuide.md` 单纯的生产出现频率统计更准）：

### 类别 A：必需配置（永远问/永远配，不设跳过选项）

- `DEV_COMMUNICATION_MODE`、`DEV_FEP_TYPE`、`DEV_PROTOCOL_TYPE`、`DEV_COMMUNICATION_SECURITY_PARAM`（原第一层逻辑不变，见下）
- `CLIENT.HES_CLIENT_USE`：从选定的安全模板 `client_id` 列表直接带出，不重新问
- `HES.PROFILE_TOPIC`：**必配，而且默认用 `ModelConfigGuide.md` 第 5 节给出的完整 JSON 数组（覆盖全部 profileType，不是只挑一条）**。之前生成时只套了单条 `{"profileType":1,"topic":"hdatadaily"}`，这是错的——要把文档里那份全量映射原样搬过来，不管当前设备实际用不用得到某个 profileType，配上不会有副作用。

**具体流程**：

1. 按第三节算出 `DEV_COMMUNICATION_MODE`/`DEV_FEP_TYPE`/`DEV_PROTOCOL_TYPE` 三项的建议值，汇总展示，`request_user_input`（2 选项）确认/调整。这三项本身取值简单（枚举/固定字符串），可以放一起确认。

2. **`DEV_COMMUNICATION_SECURITY_PARAM`：单独一个确认步骤，不要和其他项混在一起，也不要只显示"模板A"这种标签。**
   - 先把 `ModelConfigGuide.md` 3.4 节三套模板的**完整 JSON 内容**都展示出来（不是名字，是实际的 `client_id`/`security_policy` 等字段值），比如：
     ```
     模板A（高安全电表，3客户端）：
     [{"client_id":16,"security_policy":...}, {"client_id":1,...}, {"client_id":2,...}]

     模板B（高安全多客户端水表）：
     [...]

     模板C（无加密简单设备）：
     [...]
     ```
   - 再用 `request_user_input` 问："这个字段怎么处理？" 选项：`直接用模板A` / `直接用模板B` / `直接用模板C` / `参照模板修改/自定义`。
   - 选"参照模板修改/自定义"，进一步问用户具体要改哪些字段，或者直接问要不要贴一份完整的自定义 JSON。
   - 不管使用模板还是自定义 JSON，每个客户端对象的 `general_signing` 默认都必须是 `0`。如果用户贴的自定义 JSON 省略了该字段，生成最终值时自动补 `general_signing:0`；只有用户明确要求测试通用签名/ECDSA 签名链路时，才允许把指定客户端覆盖为 `1`。
   - 确认结果**必须以实际 JSON 值**存在后续所有展示里（第9节最终汇总也一样），不能只写"模板A"三个字带过——用户已经看过实际内容再选的，后面重复展示也该是实际内容，不然没法核对。

3. **`HES.PROFILE_TOPIC`：同样单独一个确认步骤，展示真实值。**
   - 先把 `ModelConfigGuide.md` 第 5 节的完整 JSON 数组（覆盖全部 profileType 的那份）**原样打印出来**，不要只说"完整映射数组"这种描述性文字。
   - 再问：`直接使用这份默认映射` / `参照这份修改后提供自己的值`。
   - 选"参照修改"，问清楚要改哪几个 profileType 对应的 topic，其余沿用默认值。

### 类别 B：按项目业务需要配置（主动判断该不该配，不是默认跳过）

- `HES.AUTOMATIC_REGISTRATION`
- `HES.FRAME_COUNTER`（需要先确定寄存器的 `register_id`——去已生成的 `output/iot_sys_ptl_obis_*.sql` 里找 Frame Counter 相关寄存器，找不到再问用户）
- `GET_WITH_LIST_MAX_COUNT`（典型默认 `15`）

这三项**不是默认跳过**，而是主动按 `ModelConfigGuide.md` 里对应示例（水表/气表设备默认配上 `HES.AUTOMATIC_REGISTRATION` + `HES.FRAME_COUNTER`）判断要不要配，判断完直接生成默认值，汇总时给用户看一眼即可，不用逐项确认。

### 类别 C：补全设备档案（按场景默认配上，不是可选跳过）

- `CLIENT.PUBLIC_CLIENT_DEFAULT`：如果类别 A 里 `CLIENT.HES_CLIENT_USE` 的客户端列表包含公共客户端（一般是 `16`），默认配上 `CLIENT.PUBLIC_CLIENT_DEFAULT = 16`，不用问。
- `CLIENT.DCU_CLIENT_DEFAULT`：如果设备是挂在 DCU 下集中抄表（`device_type` 相关或集成人员提到"这是 DCU 场景"），默认配上；不是 DCU 场景就不配，不强行问。
- `DEV_IS_FC_CACHE` / `DEV_IS_SAP_CONN` / `DEV_IS_DCU_PACKAGE_CONN` / `DEV_IS_HAND_SHAKE`：**绝大部分场景默认值就是 `0`**——按新策略，直接显式写四条 `config_value = 0` 的记录（哪怕等于表结构自身的默认值），好处是以后有人查这个型号配置全不全，一眼就能看到这四项确实配过而不是漏配，不用去纠结"是没配还是配了默认值"。除非集成人员明确说这个设备需要开启其中某一项。

### 类别 D：特殊功能配置（按需，默认不配）

`ModelConfigGuide.md` 第 6 节剩下那批（`CheckedDataType`、`CLIENT.FUNC_CLIENT`、`CLIENT.PROTOCOL_CONFIG`、`SET_PACKAGE_SIZE`、`DEVICE_COMM_PARAM.APP_CTXT_ID`、`FOTA_UPGRADE.*`、`HES.DCU_ASYNC_REPAIR`、`DCU_COMM_PARAM.DEVICE_TYPE`）——这批才是真正"大部分集成用不到"的。处理方式：一次性列出来，标注各自适用场景，然后用一次 `request_user_input` 提供 `全部跳过` 选项；如果用户要配置，直接使用工具自带的"其他"手打入口输入要配置的 `config_code` 和 `config_value`（多条配置按该表规则分隔）。选"全部跳过"就继续后续流程；用户手打内容时直接解析，不要再多问一轮"是否要输入"。

> `ModelConfigGuide.md` 里特别提醒过 `DEVICE_COMM_PARAM.APP_CTXT_ID` 和 `DCU_COMM_PARAM.DEVICE_TYPE` 前缀很像但含义不同——真要配置这两个时，把这条提醒也带给用户，避免抄错前缀。

其余 `CLIENT.HES_CLIENT_DEFAULT` / `CLIENT.SECURITY_PROTECTION_TYPE` / `CLIENT.GENERAL_SIGNING`、`ENABLE_MANUAL_REGISTER` / `COMMON_INTERVAL_BETWEEN_GET_SET`、`COLLECT_DATA_TYPE`（默认 `.DAILY.MONTHLY.ELP.PQLP.EVENT.EVENTDAILY.`）等没有强业务判断依据的配置项，按"能给默认值就直接给、汇总时一起展示"处理，不再单独打断问要不要配。

### 类别 E：用户自定义扩展配置（模板覆盖不到的新参数）

`ModelConfigGuide.md` 是知识沉淀，不代表未来不会出现新的 `config_code`（比如项目后续加了新业务、需要一个当前文档里没记录的参数）。类别 A~D 走完之后，**必须**问一句：

```
以上是按已知模板生成的配置。除此之外，还有没有其他需要额外添加的 config_code（比如模板里没覆盖的新参数）？
```

用 `request_user_input`（2 选项）：`没有，到此为止` / `有，我要补充`。

选"有"，进入逐项收集循环，每一轮问全这几个字段（一次问一个字段，不要一口气列一堆）：
1. `config_code` 是什么（自由文本，同时提醒一句"注意大小写和拼写，写错不报错只会静默失效"）
2. `config_value` 是什么（自由文本，值的格式由用户自己保证，不校验）
3. `description` 要不要自己填一句说明，还是让 Codex 按 `config_code`/`config_value` 自动生成一句摘要
4. `firm_ver` 要不要指定具体版本，不指定就用默认 `'NULL'`

收完一条，问"还要继续加吗"，用户说不要了才结束循环。收集到的这些自定义项和类别 A~D 的结果一起进入最终汇总确认。

### 汇总确认（先确认配置值，不要直接生成 SQL）

把类别 A~E 实际会写入的全部配置先汇总成一张 Markdown 表格，只展示**准备配置的最终值**，不要在同一条消息里生成 SQL，更不要调用 shell / heredoc 写 `output/*.sql`。

汇总表必须至少包含这些列，方便用户核对：

| 序号 | config_code | config_value | description | firm_ver |
|---|---|---|---|---|

`description` 字段自动生成一句简短摘要（不用问），`firm_ver` 统一 `'NULL'`（除非用户提过要分版本）。表格展示完后，必须立刻用 `request_user_input` 让用户确认下一步：

```
选项：确认无误，生成SQL / 需要修改 / 取消生成
```

- 选"确认无误，生成SQL"：才进入第五节/第六节，生成 DELETE+INSERT SQL 并写入 `output/iot_sys_model_config_<model_code>_<日期>.sql`。
- 选"需要修改"：问用户要改哪一个 `config_code` 的 `config_value`/`description`/`firm_ver`，修改后重新展示完整汇总表，再次确认。
- 选"取消生成"：停止在汇总阶段，不写 SQL 文件。

**禁止行为**：未经过这个确认选择前，不要生成 SQL、不要创建/覆盖 `output/*.sql`、不要把 SQL heredoc 和 Markdown 表格混在同一个 shell 命令里。这个表的配置项很多，先确认配置值比提前展示 SQL 更重要。

**这份最终汇总里，每个 `config_value` 都必须是实际要写进库的真实值**（完整 JSON/字符串），不能出现"模板A"这种指代性标签——用户在前面步骤已经看过真实内容并做了选择，这里再展示一遍标签等于没法核对最终生成的是不是自己选的那份。

---

## 五、执行方式

用户在第四节最终汇总里选择"确认无误，生成SQL"之后，先按**模式 B（只生成到 `output/`，不执行）**处理——这个库大概率和 `iot_sys_ptl_obis`/`iot_sys_ptl_profile` 一样只是参考/开发环境。**这是个假设，不是明确确认过的结论**，如果这张表实际上就是要写进当前连接的库，跟 Codex 说一声改成模式 A 即可。

---

## 六、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行，主键是 `(model_code, config_code, firm_ver)`：

```sql
DELETE FROM iot_sys_model_config WHERE model_code = 'YOUR_MODEL' AND config_code = 'DEV_COMMUNICATION_MODE' AND firm_ver = 'NULL';
INSERT INTO iot_sys_model_config (model_code, config_code, config_value, description, firm_ver) VALUES ('YOUR_MODEL', 'DEV_COMMUNICATION_MODE', '1', '通信模式: 长在线', 'NULL');
```

---

## 七、生成完之后必须提醒的两件事

不管这次配了多少项，SQL 生成完毕后，**必须**在回复里带上这两条（来自 `ModelConfigGuide.md` 第 12 节，别让用户自己去翻）：

1. **这张表的配置是服务启动时一次性加载进内存的，运行期间不会自动刷新。写进库之后必须重启对应服务（HES 核心服务 / HesTaskGenerateService，涉及 API 侧的话 HesApi 也要重启）才会生效。**
2. **`config_code` 是纯字符串匹配，拼错不会报错，只会静默当成"没配置"。生成的 SQL 里如果有手填/自定义的 config_code，生成前再核对一遍大小写和前缀。**

---

## 八、规则确认记录

| 问题 | 结论 |
|---|---|
| 是否要重新问 model_code | 不问，复用 `iot_sys_model` 已知值 |
| 必填4项怎么问 | 通信模式/FEP/协议类型一起汇总确认；`DEV_COMMUNICATION_SECURITY_PARAM` 和 `HES.PROFILE_TOPIC` **各自单独一步确认**，且必须展示真实 JSON 内容，不能只显示模板名 |
| 其余配置默认跳过还是默认配上 | **默认尽量配全套**（按实际项目分类的类别 A/B/C，参照 `ModelConfigGuide.md` 完整示例），只有类别 D（真正小众的特殊功能）才默认跳过 |
| 模板覆盖不到的新参数怎么办 | 类别 A~D 走完后必须问一句是否需要额外补充（类别E），需要就逐项收集 `config_code`/`config_value`/`description`/`firm_ver`，循环直到用户说够了 |
| `HES.PROFILE_TOPIC` 默认值 | 必配，用 `ModelConfigGuide.md` 第5节的**完整** JSON 数组（覆盖全部 profileType），不能只挑一条 |
| firm_ver 默认值 | `'NULL'`，除非用户提到要分固件版本 |
| 最终确认怎么做 | 先只展示准备写入的完整配置表，用 `request_user_input` 确认 `生成SQL` / `需要修改` / `取消生成`；确认前禁止生成 SQL 或写 output 文件 |
| 是否执行写库 | 假设模式 B（只生成不执行），未经明确确认，用户可随时改成模式 A |
| 生成完必须提醒什么 | 服务需重启才生效；config_code 拼写错误静默失效 |
