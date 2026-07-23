# iot_sys_feature_map 数据生成规则文档

> 用途：DLMS 设备集成 skill —— 生成功能点映射表 `iot_sys_feature_map` 的数据（换密、拉合闸、闸状态读取、手动注册等功能点的步骤配置）。
> 字段定义、`command_type` 规则、`param_value` 格式、典型配置模式、常见问题排查，**一律以 `references/FeatureMapGuide.md` 为唯一权威来源**，本文档不重复摘抄，只定义"怎么判断配哪种场景、怎么问、怎么生成"。

---

## 一、这张表的关键特点

1. **按功能点场景分四种典型模式**，不是每次都问全部字段——先判断这次要配哪种场景，再按对应模式收集。
2. **`register_id` 必须能在当前协议下找到对应寄存器**（按 `(REGISTER_ID, PTL_TYPE)` 唯一），否则运行时会报错。生成前要尽量核对，核对不到要明确告知用户风险，不能瞎编一个凑数。
3. **`client_id` 是否生效因业务而异**——换密和手动注册（`GetSetOneByOneService`）里这个字段直接生效，继电器拉合闸/状态读取里**不生效**，实际走 `iot_sys_model_config` 的 `CLIENT.FUNC_CLIENT`。生成继电器相关配置时必须提醒这一点，不能让用户误以为填了 `client_id` 就有用。
4. **有一个已知的可疑配置模式要规避**：`command_type='KAFKA_PUSH_ALARM'` 且 `register_id` 为空，文档明确说当前代码没有对应处理分支、还会被判定为配置错误。不要主动生成这种配置，除非用户明确说已经确认有额外代码路径处理。

---

## 二、字段清单

主键：`(feature_point, model_code, register_id)`（详见 `FeatureMapGuide.md` 第 1 节）

| 字段 | 来源 |
|---|---|
| `feature_point` | 按选定场景的命名规则拼接（换密/拉合闸/状态读取有固定前缀，见第四节），或用户直接指定 |
| `model_code` | 复用 `iot_sys_model` 步骤已生成的值，不重新问 |
| `register_id` | 按场景需要问用户，或从已生成的 `output/iot_sys_ptl_obis_*.sql` 里找对应寄存器，找不到要明确告知 |
| `param_value` | 按场景使用不同 JSON 格式（显示映射/下发参数），见 `FeatureMapGuide.md` 第 5 节，生成前展示真实值确认 |
| `description` | 不影响业务逻辑，自动生成一句摘要，不用问 |
| `register_index` | 步骤顺序号，从 0 开始，按场景固定或按收集顺序自动编号 |
| `success_to_next` | 主要影响拉合闸场景，其余场景按需询问，默认 `0` |
| `interval_to_next` | 等待毫秒数，按场景给建议默认值，问要不要调整 |
| `command_type` | 按 `FeatureMapGuide.md` 第 4 节规则确定，不同场景有不同典型值 |
| `client_id` | 只在换密/手动注册场景问，继电器相关场景不问（不生效，提醒改查 `CLIENT.FUNC_CLIENT`） |

---

## 三、判断这次配置哪种功能点场景（循环，不是单选一次）

**这不是"选一次场景就定型"的单选，是一个循环**：每配完一个场景，都要回到这个问题重新问一次要不要继续配下一个，不能配完就直接结束或者只允许补一轮"额外字段"。用 `request_user_input`（4 选项，覆盖 `FeatureMapGuide.md` 快速决策树的四类）：

```
这次要配置的功能点是：
1. 换密（change key）
2. 继电器拉合闸（relayControl relayOn/relayOff）
3. 继电器状态读取（relayState read，不含拉合闸动作）
4. 手动注册 / 其他多步骤 Get-Set-Action
```

配完第三节里选中的场景（走完第四节对应的收集流程）之后，**直接回到这个四选一再问一次**，不要跳到"是否需要额外补充"这种简化收尾。只有用户明确表示"够了/不用再配了"才结束循环，进入第九节的汇总确认。

这样同一次会话里可以连续配"拉闸 ControlTask" → "合闸 ControlTask" → "拉闸 HomeControl" → "换密" 等任意组合和顺序，不会被"选完一个场景就只能走自定义补充"卡住——`ControlTask` 和 `HomeControl` 是两个不同的 `feature_point`，本来就不是互斥选项，很正常需要都配。

如果都不是（自定义功能点），用户可以通过工具自带的"其他"手打说明，按第 4.4 节的通用多步骤方式处理，处理完同样回到这个循环。

---

## 四、各场景生成逻辑

### 4.1 换密（fp.changeKey.change.{KeyType}.{ClientId}）

1. 问 `KeyType`：`request_user_input`，`GAK`/`GUEK`/`GBEK`/`KEK` 四选项（`LLS` 及其他类型走"其他"手打）。
2. 问 `client_id`（数字，现场常见 `48`，但不同设备可能不同，不能假设）。
3. 问"只改密钥"还是"改密钥+验证读取"（`request_user_input` 2 选项，对应 1 条或 2 条记录，超过 2 条文档说明代码判定为配置错误，不能生成 3 条以上）。
4. `register_id`：
   - 第 0 步（改密钥对象）：去已生成的 OBIS 数据里找 Security Setup / Association LN 相关的 change_key 寄存器，找不到问用户。
   - 第 1 步（验证用，若选了"改密钥+验证"）：常见是标准逻辑名寄存器（如 `E-Meter Serail number` 或 `1_0.0.96.1.0.255_0_2`），按已生成的 OBIS 数据核对。
5. `command_type`/`param_value` 通常留空，`success_to_next`/`interval_to_next` 按换密场景默认 `0`。

### 4.2 继电器拉合闸（fp.relayControl.relayOn / relayOff）—— 二步或三步，ControlTask/HomeControl 可以都配

1. 问拉闸还是合闸：`request_user_input`（2 选项：`relayOff` 拉闸 / `relayOn` 合闸）。
2. 问业务来源后缀：`request_user_input`（2 选项：`ControlTask` / `HomeControl`）。**这两个不是互斥选项**——`fp.relayControl.relayOff.ControlTask` 和 `fp.relayControl.relayOff.HomeControl` 是两个不同的 `feature_point`，本来就可能都要配。如果用户在循环里又选了"继电器拉合闸"、同一个动作方向但选了另一个后缀，正常继续配，不要因为"已经配过拉闸"就跳过或当成重复——真正的重复判断是"同一个 `feature_point` 下出现了同一个 `register_id`"，那才需要在第六节里拦。
3. 问要配几步：`request_user_input`（2 选项：`2步（动作+读逻辑闸状态）` / `3步（动作+读逻辑闸状态+读物理输出状态）`）。
4. **第 0 步（拉/合闸动作）**：`register_id` 去 OBIS 数据 / register 清单里找拉合闸寄存器（现场常见的是符号名如 `standardRelayOff`/`standardRelayOn`，不一定是数字编码，按协议实际配置核对），`command_type` 固定 `GET_SET_LIST`，`success_to_next` 固定 `1`，`interval_to_next` 问具体等待时间（现场示例里出现过 `2000` 和 `300` 两种，问清楚具体设备用哪个，不要固定套一个默认值）。
5. **第 1 步（读逻辑闸状态，register_id 常见 `readControlState`）**：`param_value` 按 `FeatureMapGuide.md` §5.2 的 `displayParse` 格式，**先把默认的显示映射 JSON 完整展示出来**（如 `{"displayParse":[{"dataItemType":22,"dataItemValue":"0","display":"DISCONNECTED"},...]}`），问"直接用还是要调整"，不要只说"套用默认映射"。
6. **如果选了三步，第 2 步（读物理输出状态，register_id 常见 `readOutputState`）**：同样先展示默认 `displayParse` JSON（注意这一步现场示例的 `dataItemType` 是 `3`/布尔类型，不是 22，取值是 `"false"`/`"true"`，和第 1 步的映射格式不完全一样，别直接复制第 1 步的 JSON），问是否调整。

### 4.3 继电器状态读取（fp.relayState.read.relayControl）

1. `register_id`：可以配多个状态寄存器，问清楚有几个、分别是什么。
2. `param_value`：按 §5.1 数组格式的显示映射，同样先展示真实 JSON 内容再问是否调整。
3. `register_index` 按用户给的寄存器顺序编号。

### 4.4 手动注册 / 其他多步骤 Get-Set-Action（fp.manualRegister.getSet.oneByOne 或自定义功能点）

逐步骤收集，循环直到用户说完（类似其他表的"自定义扩展"循环）：
1. 这一步的 `register_id`（提醒：`register_id=9300` 且不填 `param_value` 会被代码自动当成"设置当前时间"，不用手动填参数）
2. `command_type`（`GET_REQUEST`/`SET_REQUEST`/`ACTION_REQUEST`等，参考 `FeatureMapGuide.md` 第 4 节）
3. 如果是 SET/ACTION 且需要参数，`param_value` 按 §5.3 的 DataParam 格式，提醒"如果用到 `${...}` 占位符，文档里没看到自动替换逻辑，需要确认上游有没有处理"。
4. `success_to_next`/`interval_to_next`（默认建议参考现场示例：关键前置步骤 `success_to_next=1`）
5. 问"还有下一步吗"，用户说没有了才结束循环，最后按收集顺序编 `register_index`。

**特殊限制要主动检查**：多个 `register_id` 用 `,,` 拼接的步骤只能是 GET，且不能带 `param_value`；SET/ACTION 步骤不能一次配多个 `register_id`。生成前如果发现用户的描述违反这两条，要指出来，不能硬生成。

---

## 五、生成前必须核对/提醒的事

1. **`register_id` 有效性**：尽量去已生成的 `output/iot_sys_ptl_obis_*.sql` 里核对这个 `register_id`（或其 `register_code`）在当前 `ptl_type` 下存在。核对不到，明确告诉用户"这个寄存器在已生成的 OBIS 数据里没找到，运行时可能报 `register id has not been configured`，请确认拼写或确认是否已配置"。
2. **`client_id` 生效范围**：继电器相关场景（拉合闸/状态读取）生成完，提醒用户"这张表的 `client_id` 对继电器业务不生效，如果需要指定客户端，要去 `iot_sys_model_config` 配 `CLIENT.FUNC_CLIENT`"。
3. **不要生成 `KAFKA_PUSH_ALARM` 模式**：除非用户明确要求且确认这是有意为之。

---

## 六、跨场景的唯一性检查

同一个 `feature_point + model_code` 下不能出现重复的 `register_id`（主键约束）。因为第三节是循环收集多个场景，生成 SQL 前要检查一遍本次收集到的所有记录，有没有同一 `feature_point` 下 `register_id` 撞了——`ControlTask` 和 `HomeControl` 是不同的 `feature_point`，天然不会撞；真正可能撞的是同一场景配置了两次类似的步骤（比如不小心把拉闸配置重复走了一遍循环）。发现重复要指出来，问用户是要覆盖还是保留其中一条。

---

## 七、SQL 格式

按 `db_helpers.md` 第四.1节：先 DELETE 再 INSERT，每条语句单行，按 `(feature_point, model_code, register_id)` 匹配：

```sql
DELETE FROM iot_sys_feature_map WHERE feature_point = 'fp.changeKey.change.GAK.48' AND model_code = 'YOUR_MODEL' AND register_id = '64_0.0.43.0.3.255_1_2';
INSERT INTO iot_sys_feature_map (feature_point, model_code, register_id, param_value, description, register_index, success_to_next, interval_to_next, command_type, client_id) VALUES ('fp.changeKey.change.GAK.48', 'YOUR_MODEL', '64_0.0.43.0.3.255_1_2', null, '', 0, 0, 0, '', 48);
```

---

## 八、执行方式

按之前几张表的默认假设，先按**模式 B（只生成到 `output/`，不执行）**处理。**这是个假设，不是明确确认过的结论**，如果这张表实际上就是要写进当前连接的库，跟 Codex 说一声改成执行写入即可。

---

## 九、生成完之后必须提醒的事

来自 `FeatureMapGuide.md` 第 9 节：

1. **这张表在 `MemoryCacheCenter.CacheInitFromDB()` 里一次性加载进内存，代码没有看到独立的定时刷新逻辑，改完建议重启使用该缓存的服务，或确认当前部署有没有触发缓存重新初始化的机制。**
2. 涉及继电器场景时，重复提醒 `client_id` 不生效、要检查 `CLIENT.FUNC_CLIENT`。

---

## 十、交互流程

1. 复用已知的 `model_code`（不重新问）
2. `request_user_input`：判断配哪种场景（第三节，4 选项）
3. 按场景分支收集字段（第四节），复杂的 `param_value` 单独展示真实值确认（拉合闸场景额外问二步/三步、拉/合闸、ControlTask/HomeControl）
4. 配完这一个场景，**回到步骤 2 重新问一次**，不要跳去问"是否额外补充"——同一个循环持续到用户说够了为止，中途可以任意切换场景（比如配完拉闸 ControlTask 后接着配换密，再回来配拉闸 HomeControl）
5. 循环结束后，生成前核对 `register_id` 有效性（第五节）和跨场景唯一性（第六节），发现问题明确提示
6. 汇总 + 生成 SQL 一起展示，一次性确认（`执行写入`/`只保存不执行`/`需要修改`，和 `iot_sys_model` 的合并确认方式一致）
7. 写入 `output/iot_sys_feature_map_<model_code>_<日期>.sql`
8. 汇报统计信息 + 第九节的必提醒事项

---

## 十一、规则确认记录

| 问题 | 结论 |
|---|---|
| 怎么判断配哪种场景 | `request_user_input` 四选一（换密/拉合闸/状态读取/手动注册及多步骤），都不是就走通用多步骤方式 |
| 场景之间怎么衔接 | **循环**，配完一个场景回到四选一重新问，不是"选一次+补一轮"，用户说够了才结束 |
| 拉合闸的步数/后缀怎么定 | 二步还是三步用 `request_user_input` 问；`ControlTask`/`HomeControl` 不互斥，都可以配，不是单选后就排斥另一个 |
| register_id 怎么保证有效 | 尽量去已生成的 OBIS 数据里核对，核对不到要明确提示风险，不瞎编 |
| client_id 生效范围 | 换密/手动注册生效，继电器场景不生效（提醒改查 CLIENT.FUNC_CLIENT） |
| 已知的坑怎么规避 | 不主动生成 `KAFKA_PUSH_ALARM` 且 `register_id` 为空的配置；多register GET不能带参数；SET/ACTION不能配多个register |
| 跨场景怎么查重 | 同一 `feature_point` 下 `register_id` 不能重复，生成前统一检查一遍收集到的所有记录 |
| 是否执行写库 | 假设模式 B（只生成不执行），未经明确确认，用户可随时改成执行 |
