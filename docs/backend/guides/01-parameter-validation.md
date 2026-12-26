# 参数校验入门：从已经写过的 if 开始

你可能已经在新增基金的接口里写过“名称为空就返回错误”。例如下面这种判断，你很可能已经见过：name 不是字符串，或者 name.strip() 后没有内容，就拒绝继续保存。**这就是参数校验，你并不是从零开始学习另一个功能。**

本项目的 backend/app/routes/funds.py 已有 parse_fund_payload，里面就在检查名称和基金代码。接下来要学的是：怎样判断已有检查够不够、怎样处理可选字段和限定选项，以及规则重复后怎样把它们整理成易用的函数。

先带着一个熟悉的问题往下读：使用者点了“保存”，我们该在什么条件下继续处理，什么条件下告诉他“这里不对，请先改这里”？本篇用“基金录入预览”演示，不保存记录，方便先把输入处理看清楚。实际业务可能还有唯一性、权限、日期等要求，不能把这个小例子的规则当作所有接口的标准。

## 阅读和练习安排

| 顺序 | 内容 | 预计时间与依据 | 产出 |
| --- | --- | --- | --- |
| 先做 | 第 1–4 节：看懂已有判断，再运行基础 demo | 60–90 分钟：阅读 20–30、复制启动 15、手动请求 25–45 | 能拒绝名称和代码的非法输入 |
| 再看 | 第 5 节：常见场景与限定选项 | 40–60 分钟：场景理解 20–30、选项练习 20–30 | 能区分不传、null、空串与非法选项 |
| 按需做 | 第 6.1–6.6 节：拆分职责与复用 | 75–105 分钟：比较规则 35、读代码 15、替换并核对 25–55 | 能复用文本校验 |
| 选读 | 第 6.7–6.8 节：命名和 Pydantic | 15–25 分钟：对照名称与声明阅读 | 能看懂常见 Schema 类名 |

每段可以分开完成，不要求一次学完。前置条件是会运行 Flask 路由和使用现有虚拟环境。手写 demo 无需新依赖、不连接数据库；命名选读部分也不要求安装 Pydantic。学完后可继续阅读 [异常分类与基础日志](02-errors-and-logging.md)。

**复制代码前先看用途标记：**“完整代码”可以按步骤保存运行；“阅读用片段”只用来比较思路，不要覆盖现有文件；第 6 节“替换”说明只适用于练习 demo。文中路径与命令均以 WSL 的 /mnt/d/people/find_gold 为例；若你的项目或虚拟环境位置不同，改为实际路径，并在 WSL 终端执行。预期结果只说明应观察什么，不代表已经替你运行。

## 1. 为什么要做

Validation（参数校验）是判断外部输入是否符合接口约定。后端收到的请求只是“一份待检查的数据”，不能因为它来自自己的页面，就直接相信其中的类型和值。

### 1.1 前端校验和后端校验各解决什么问题

前端校验主要帮助使用者及时纠正输入，例如名称没填时，点击保存就提示。后端校验决定这些数据能否进入业务处理，因为请求也可能来自 curl、旧版前端、脚本或存在错误的客户端。

例如页面把名称限制在 100 个字符，但脚本仍可以发送 101 个字符。只限制页面，后端依旧会收到超长名称。后端独立执行同一条规则，才能让不同调用方式得到一致的结果。

### 1.2 跟着一次“新增基金并保存”，看校验在哪里发挥作用

先站在使用者的角度：他在页面填写名称“示例基金”、代码“000001”，然后点击“保存”。他想知道的是基金有没有创建成功；后端则需要逐步确认输入能不能用、这次操作是否允许、保存是否成功。

这里以新增基金讲解完整过程，**只是帮助理解处理顺序**。后面的可运行 demo 只做预览，不会真的保存；表中页面提示是展示建议，不表示当前前端已经实现这些效果。

**第一步：使用者点了保存，请求里到底带了什么？**

正常情况下，前端发送一个 JSON 对象：

```json
{"name":"示例基金","fund_code":"000001"}
```

但不能只考虑正常情况。例如名称没填时，页面可能发送空字符串，也可能因客户端实现不同而漏掉 name 字段；接口调用脚本还可能错误地发送数组。下面把同一次新增操作可能遇到的情况串起来看：

| 使用者或调用端做了什么 | 后端收到什么或遇到什么 | 不检查就继续的风险 | 应在哪一步处理 | 调用者应得到什么 |
| --- | --- | --- | --- | --- |
| 漏填名称，仍发出保存请求 | name 缺失或为 "" | 读字段、处理文本时出错，或接受无效名称 | 参数校验 | 400，指出名称需要填写 |
| 名称填了几个空格 | name="   " | 页面显示了一条看似没名称的记录 | 参数校验，去空格后检查内容 | 400，指出名称不能为空 |
| 客户端把名称构造成数组 | name=["示例基金"] | 后续调用 strip() 时发生类型异常 | 参数校验，先查类型 | 400，指出名称输入不符合规则 |
| 名称和代码正常，但代码已经录过 | 输入格式合法，已有记录使用代码 000001 | 再次创建重复对象，或写入时发生唯一约束冲突 | 参数通过后的业务逻辑检查，另保留数据库约束 | 按契约返回 409，提示代码已存在 |
| 名称和代码正常，但服务取数失败 | 例如查询重复代码时连接失败 | 无法判断是否重复，也无法正常完成操作 | 异常处理 | 500，给通用失败提示；后端记录原因 |
| 名称和代码正常，业务检查允许，保存完成 | 得到新记录 | 满足这些条件才能报告创建成功 | 正常处理 | 200，返回新记录 |

这些不是要求同一次请求依次制造所有错误，而是**同一操作在不同输入和前置状态下，会走不同的处理分支**。输入错误应先明确拒绝；只有参数通过，才继续检查已有数据和执行保存。数据库在这里是业务过程的一部分，输入也可能被用于纯计算，下一节会给出不访问数据库的例子。

对于取数或保存失败，页面不能一律声称“没有保存”。例如查询重复代码时就失败，尚未执行写入；如果是在写入或提交附近出错，则要根据实际结果判断。这里先认识参数问题与系统故障的区别，异常分类见下一篇；写入结果确认与事务处理不在这两份入门文档的实现范围内。

**第二步：回到已经熟悉的 if，看看它保护了什么。**

本项目 backend/app/routes/funds.py 的 parse_fund_payload 已经包含这条判断：

```text
if not isinstance(name, str) or not name.strip():
    details.append({"field": "name", "message": "基金名称不能为空"})
```

这是现有代码的阅读摘录，不是要求替换文件。isinstance 检查类型；strip 去掉首尾空白；append 把字段错误加入列表。按顺序读：

1. 先判断 name 是否为字符串。缺字段时 get 得到 None，或传入数组时，这一步就知道类型不符合预期。
2. or 从左向右判断：左边已经为真，就不执行右边。因此不会对 None 或数组调用 strip()，避免检查输入时自己先报错。
3. 对字符串去首尾空白，再判断有没有实际内容。"" 与 "   " 都会被拒绝。
4. 把错误记录到 details；后面已有 if details 判断会返回错误响应，停止本次处理。有其他字段错误时，也可以一起提示。

所以，这几行本身已经是有效的校验，保护的是**后续使用名称的逻辑**。不过当前这条判断把缺失、错误类型、空白名称共用一条“基金名称不能为空”提示，也还没有覆盖最大长度；后面的教学 demo 会把类型和长度规则表达得更明确。

这里的“不检查就继续”是对比思路，并非断言当前正式接口没有校验。要判断项目现状，仍应看实际入口和完整代码。

**第三步：把后端判断对应回使用者能看懂的提示。**

比如后端明确返回：

```json
{"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"name","message":"基金名称不能为空"}]}
```

HTTP 状态为 400。前端便可以在名称输入框旁提示“基金名称不能为空”，使用者补填后重新提交，而不必猜测是不是网络坏了。

如果参数已经合法，业务检查发现基金代码重复，则应按项目契约提示“基金代码已经存在”，而不是让使用者继续修改名称。如果内部服务失败，则应提示本次操作未正常完成，并由开发者看日志排查。错误归类不同，使用者接下来采取的动作也不同。

从这个场景可以看到，参数校验承担的是“把不符合输入约定的数据挡在后续处理前，并说明哪里需要修改”。**参数通过不等于创建成功**：后面仍有业务逻辑检查与实际处理。提取校验函数或改用 Pydantic，只是改变这部分规则的组织方式，不会替代后面的判断。

### 1.3 输入错误也会让业务逻辑算错，而且不一定报异常

假设要预览一次基金买卖后的份额：原有 1000 份，本次买入 100 份，预期结果是 1100 份。程序根据 operation_type 决定加还是减。

**阅读用简化片段，位置：backend/learning_demos/validation_demo.py；不替换原 demo。** calculate_shares 是本例自定义的份额计算函数，接收原份额、操作类型和变动份额，只演示买入与卖出两个分支，不访问数据库。

```python
def calculate_shares(initial_shares, operation_type, change_shares):
    shares = initial_shares
    if operation_type == "buy":
        shares += change_shares
    elif operation_type == "sell":
        shares -= change_shares
    return shares
```

| 输入 | 代码如何执行 | 返回结果 | 是否符合预期 |
| --- | --- | --- | --- |
| calculate_shares(1000, "buy", 100) | 进入买入分支，加 100 | 1100 | 符合 |
| calculate_shares(1000, "sell", 100) | 进入卖出分支，减 100 | 900 | 符合 |
| calculate_shares(1000, "buuy", 100) | 两个分支都不进入，直接返回原份额 | 1000 | 不符合；应拒绝非法类型 |

第三行不会触发数据库错误，甚至不会产生 Python 异常。如果接口继续把 1000 当成有效结果返回，页面就会显示一次“处理成功但结果错误”的预览。

此时需要的校验是：operation_type 必须是字符串，并且只能从允许的类型中选择。非法值应在计算前明确被拒绝，不能当成“没有发生交易”。第 5.5 节会给出这种限定选项的通用写法。

这个例子来自本项目按操作类型分支计算持仓的业务形态，但代码经过简化。当前正式新增操作接口已经检查 buy、sell、dividend_cash，本例不表示正式入口会接受 buuy，也不表示生产中已经出现过这种记录。实际项目还要检查份额的类型、正负和业务约束；本例专门突出操作类型的影响。

同样，起止日期顺序错误，可能让查询安静地返回空列表；折扣范围不合法，可能算出不符合业务的价格。输入校验既保护写库，也保护查询、计算和分支判断。**只要外部输入会影响后续处理，就需要确认它符合该处理的前提。**

数据库的 NOT NULL、唯一约束、字段长度等保护仍有作用，但不能覆盖所有输入规则。例如只读预览根本不写数据库，名称只有空格也可能满足数据库非空约束。对能提前判断的问题，接口应指出具体字段和规则；对并发重复写入，仍需数据库唯一约束兜底。

### 1.4 校验、整理、业务处理分别做什么

| 阶段 | 要回答的问题 | 例子 |
| --- | --- | --- |
| 校验 | 输入能不能接受？ | 名称必须是字符串，长度不能超过 100 |
| 整理 | 合法输入如何统一表示？ | 去掉名称首尾空格 |
| 业务检查 | 当前数据状态是否允许操作？ | 基金是否存在、基金代码是否重复 |
| 业务处理 | 合法且允许的操作怎么执行？ | 新建基金并写入数据库 |

本例把整理后的输入放在 cleaned 中。后续应使用 cleaned，而不是校验完又从原请求取一次未经整理的数据。

整理方式也要有明确规则：名称可以去首尾空格；密码不应随意 strip；基金代码不能用 str(1) 猜回丢失的前导零；金额的小数位如何处理需要先确认接口约定。

处理顺序为：**确认请求体能读取 → 确认是对象 → 检查字段是否提供 → 检查 null → 检查类型 → 整理允许整理的内容 → 检查范围和组合规则 → 业务检查 → 处理。**

### 1.5 我已经在路由里写了校验，为什么还要提取函数？

如果你的路由已经按接口规则检查类型、空值和范围，并且错误时停止处理，那么你已经做了参数校验。**写在路由函数里面，不代表校验写错了。**

要分开看两个问题：

| 问题 | 判断依据 | 例子 |
| --- | --- | --- |
| 校验规则是否正确、完整 | 是否符合约定，能否正确接受或拒绝输入 | 可选备注允许不传，但传数字时必须拒绝 |
| 校验代码是否容易维护 | 是否容易找到、复用和修改规则 | 三个接口各写一份名称校验，后来只改了一份 |

提取函数解决的是第二个问题。它不会自动补齐漏掉的规则，也不保证函数内部一定写对。如果旧代码没检查最大长度，原样搬到新函数后仍然漏检；这是补规则的工作，需要单独说明。

例如新增和编辑接口都已经写了名称校验。后来发现空字符串判断有遗漏：各复制一份时，需要找到两处并同步修复；共用同一个文本校验函数时，可以集中修复这条共用规则。若只是最大长度从 100 改成 80，而两处分别传入 max_length=100，仍需同步调整两处参数；提取函数不会自动集中所有业务配置。代码只有一个小接口时，可以先写在一起，等职责开始混杂或规则重复再提取。

本篇的基础 demo 已经把字段检查放进 validate_fund，路由负责接收请求和组织响应。第 6 节是在这个基础上进一步复用多个字段的文本规则。学习顺序是：

1. 看懂一条校验为什么需要，以及它接受、拒绝哪些输入。
2. 看懂校验和后续处理分别在做什么，先提取到同文件的两个函数。
3. 多个字段或接口确实有共同规则时，再提取公共函数。
4. 跨模块复用时，再考虑移到公共文件；不要求一开始就建很多目录。


### 1.6 本篇聚焦参数校验，但业务中的检查仍然需要

本篇主要教“输入是否符合接口约定”。校验类或公共函数通过后，只能说明输入可以交给后续逻辑处理，不能说明这次操作一定允许执行。

| 检查 | 需要什么信息 | 通常放在哪里 |
| --- | --- | --- |
| 名称是否为字符串、长度是否超限 | 当前请求的字段 | 参数校验函数或 Schema |
| 操作类型是否在 buy、sell、dividend_cash 中 | 当前请求的字段和允许选项 | 参数校验函数或 Schema |
| 开始日期是否晚于结束日期 | 同一请求中两个已解析日期 | 输入组合规则，可在模块校验函数中判断 |
| 基金 ID 对应的基金是否存在 | 当前数据库数据 | 路由后续业务检查，或其调用的业务函数 |
| 基金代码是否已被其他基金占用 | 当前数据库数据 | 路由后续业务检查，最终仍需唯一约束 |
| 当前剩余份额能否支持卖出 | 持仓与历史操作、已确认业务规则 | 后续业务逻辑；本项目是否启用须先确认 |

例如 fund_code="000001" 满足字符串、非空、长度规则，但数据库可能已经有这个代码。参数校验可以通过，创建操作仍需按接口约定拒绝重复。fund_id=999 也可能是合法的正整数，却没有对应基金；不能把“类型正确”当成“记录存在”。

所以你在路由里继续写“如果基金不存在，就返回错误”，是必要的业务判断，不与提取参数校验矛盾。规模较大时可以把这些业务判断放到业务函数，路由调用即可；本篇不要求现在重构分层，也不要求把所有检查塞进 Schema。

上表中的超额卖出仅用于说明业务判断，本项目是否启用仍须确认。校验规则是否齐全与代码放在哪个文件是两个问题；保留在路由中的业务判断不因提取 Schema 而多余。

“逻辑校验”的叫法有时同时指输入组合规则和依赖业务状态的检查。遇到这个说法时，先问“需要哪些信息”，而不是只凭名称决定代码位置。需要业务数据的规则不能因为换成 Pydantic 就被遗漏。

后面完整 Pydantic demo 仍只做预览，不访问数据库，因此不会执行基金存在性、重复性检查。它的 200 只表示输入预览成功，不表示基金已经创建、代码一定可用或业务处理一定成功。


## 2. 本例接口约定

先运行第 4 节基础版，再按第 6.3 节替换为扩展版；第 6.9 节是独立 Pydantic 对照接口，第 6.10 节集中列出差异。不要同时复制两版同名函数到一个文件。

接口名称：基金录入预览 / preview_fund。
方法与路径：POST /api/v1/demo/funds/preview。
用途：返回校验后的数据，供学习使用，不写数据库。
请求头：Content-Type: application/json；无需认证。
关联接口：无，不替代项目的新增基金接口。

| 字段 | 类型 | 必填 | 示例 | 约束 |
| --- | --- | --- | --- | --- |
| name | string | 是 | 示例基金 | 去掉首尾空格后，长度 1–100 |
| fund_code | string | 是 | 000001 | 去掉首尾空格后，长度 1–20；不限制为纯数字 |

代码保持字符串，避免前导零丢失。以上长度对应当前基金表；是否增加六位数字等规则，需要另行确认业务。

成功 HTTP 200：code 为整数 0，message 为字符串 ok，data 为对象，包含字符串 name、fund_code。
失败 HTTP 400：code 为字符串 VALIDATION_ERROR，message 为字符串，details 为数组；数组每项包含字符串 field、message。

400 表示本例请求不符合输入约定；并非所有校验库或项目都必须选择 400。这个练习把错误 Content-Type 也统一为 400，实际项目可按契约使用 415。基础版忽略未声明字段，第 6.3 节的扩展版才改为拒绝；不要把两版预期混用。

## 3. 先认识代码里的工具

以下内容都是本例会用到的 Python 或 Flask 工具：

| 名称 | 作用 |
| --- | --- |
| Flask(__name__) | 创建 Flask 应用，__name__ 帮助 Flask 定位当前模块 |
| @app.post(...) | 装饰器：让下方函数处理指定路径的 POST 请求 |
| request | 读取当前 HTTP 请求 |
| request.is_json | 判断请求头是否表示 JSON |
| request.get_json(silent=True) | 读取 JSON；解析失败返回 None，由本例统一返回校验错误 |
| jsonify(...) | 将字典转换为 JSON HTTP 响应 |
| isinstance(...) | 检查值的类型 |
| str.strip()、len(...) | 去掉首尾空白、获取长度 |
| list.append(...) | 收集一个字段错误 |
| dict.get(...) | 读取字段，字段缺失时返回 None |
| app.run(...) | 启动本地练习服务 |

## 4. 按顺序操作

1. **建立独立目录。** 目的是把练习与正式路由分开，避免复制时覆盖业务代码。不分开容易把预览接口误认为已经保存数据。

   执行目录：WSL 的项目根目录。

   ```bash
   cd /mnt/d/people/find_gold
   mkdir -p backend/learning_demos
   cd backend
   source .venv/bin/activate
   python -m pip show Flask
   ```

   命令说明：mkdir -p 创建目录；source 激活已有虚拟环境；pip show 检查当前 Python 环境是否已有 Flask。若使用的虚拟环境目录不同，请改成实际路径；已有环境即可，不必重复安装。

   如果 backend/.venv/bin/activate 不存在，先确认是项目使用了别的环境位置，还是尚未准备 WSL 环境；不要把 Windows 的 .venv/Scripts/activate 当成同一个路径。可在 backend 执行 ls -la .venv，并联系任务提供者确认环境。本文不要求为了练习重建或覆盖现有环境。

2. **新建 backend/learning_demos/validation_demo.py。** 在编辑器中复制以下完整代码。先检查类型，再检查空值和长度，避免错误输入在 strip() 等操作中引发异常；错误统一收集，前端才能知道需要修改哪个字段。

   ```python
   from flask import Flask, jsonify, request

   app = Flask(__name__)


   def validation_error(details):
       return jsonify({
           "code": "VALIDATION_ERROR",
           "message": "参数校验失败",
           "details": details,
       }), 400


   def validate_fund(data):
       details = []
       cleaned = {}

       # 这里只抽取两个字段共用的规则，不引入复杂校验框架。
       for field, label, max_length in [
           ("name", "基金名称", 100),
           ("fund_code", "基金代码", 20),
       ]:
           value = data.get(field)
           if not isinstance(value, str):
               details.append({
                   "field": field,
                   "message": f"{label}必须是字符串，且不能为空",
               })
               continue

           value = value.strip()
           if not value:
               details.append({
                   "field": field,
                   "message": f"{label}不能为空",
               })
           elif len(value) > max_length:
               details.append({
                   "field": field,
                   "message": f"{label}不能超过{max_length}个字符",
               })
           else:
               cleaned[field] = value

       return cleaned, details


   @app.post("/api/v1/demo/funds/preview")
   def preview_fund():
       if not request.is_json:
           return validation_error([{
               "field": "body",
               "message": "Content-Type 必须是 application/json",
           }])

       data = request.get_json(silent=True)
       if not isinstance(data, dict):
           return validation_error([{
               "field": "body",
               "message": "请求体必须是合法的 JSON 对象",
           }])

       cleaned, details = validate_fund(data)
       if details:
           return validation_error(details)

       # 只有校验全部通过，才进入后续处理。本例只做预览。
       return jsonify({"code": 0, "message": "ok", "data": cleaned})


   if __name__ == "__main__":
       app.run(host="127.0.0.1", port=5001, debug=False)
   ```

   validate_fund 是本例自定义的字段校验函数，只返回数据和错误，不依赖 HTTP 请求；validation_error 是把错误包装成响应的函数。cleaned 存放通过检查的数据，details 存放错误。continue 表示当前字段已不合法，跳过后续字符串操作。

   cleaned, details = validate_fund(data) 会把函数返回的两个值分别赋给两个变量。空列表 [] 表示没有错误，if details 表示错误列表里已有内容；return 会结束当前函数，所以非法输入不会继续到下面的成功响应。return jsonify(...), 400 是 Flask 支持的“响应和状态码”写法。长度检查在去空格后进行，避免把允许整理的空格当成名称内容。

3. **启动服务。** 启动后保留这个终端；不启动服务，curl 无法连接。

   执行目录：WSL 的 backend，虚拟环境已激活。

   ```bash
   cd /mnt/d/people/find_gold/backend
   python learning_demos/validation_demo.py
   ```

4. **另开 WSL 终端发送请求。** 手动比较正常与错误输入，确认校验发生在后续处理之前。curl -i 显示 HTTP 状态，-H 设置请求头，-d 发送请求体并默认使用 POST。

   执行目录：WSL 的 backend。

   ```bash
   cd /mnt/d/people/find_gold/backend

   # 正常：200；名称被去掉首尾空格，代码保留前导零。
   curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":" 示例基金 ","fund_code":"000001"}'

   # 缺字段：400，指出 name。
   curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"fund_code":"000001"}'

   # 类型错误：400，指出 fund_code。
   curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":1}'

   # 空白名称：400，指出 name。
   curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"   ","fund_code":"000001"}'

   # 非法 JSON：400，指出 body。
   curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{'
   ```

   成功响应示例：

   ```json
   {"code": 0, "message": "ok", "data": {"name": "示例基金", "fund_code": "000001"}}
   ```

   缺字段、类型错误、空白名称分别得到以下响应（均为 HTTP 400）：

   ```json
   {"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"name","message":"基金名称必须是字符串，且不能为空"}]}
   ```

   ```json
   {"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"fund_code","message":"基金代码必须是字符串，且不能为空"}]}
   ```

   ```json
   {"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"name","message":"基金名称不能为空"}]}
   ```

## 5. 常见校验场景：先把字段规则写完整

### 5.1 “可选”不等于“随便传什么都可以”

以练习用的可选备注 remark 为例。这里只是举一个例子，用于第 6.3 节替换后的扩展 demo；基础 demo 还没有校验 remark，不能直接拿基础版验证下面这张表。实际备注是否允许 null、空串，应由业务决定。这不是给正式基金接口新增字段：

| 请求中的情况 | 含义 | 本练习的处理 |
| --- | --- | --- |
| 没有 remark 这个键 | 没有提供这个字段 | 创建预览不返回该键；局部编辑时保持旧值 |
| "remark": null | 明确提交空值 | 允许，整理结果为 Python 的 None |
| "remark": "" | 明确提交空字符串 | 允许，整理结果为 "" |
| "remark": "   " | 提供了只有空格的字符串 | 去空格后得到 ""，允许 |
| "remark": "  重点观察  " | 提供了有效备注 | 整理为 "重点观察" |
| "remark": 123 | 提供了错误类型 | 返回 400，不能因为可选就跳过校验 |
| remark 超过 255 个字符 | 提供了过长内容 | 返回 400 |

这里分别约定了三个独立问题：

- **必填：** 这个键必须出现在请求里吗？
- **允许 null：** 出现了这个键，其值可以是 null 吗？
- **允许空字符串：** 是字符串时，去空格后可以没有内容吗？

本练习保留 null 和空字符串的区别。真实项目也可以约定统一转换成 null，但必须在接口文档写明，前后端一致执行。

Python 中，JSON 的 null、false、true 分别转换为 None、False、True。data.get("remark") 对“没传”和“传了 null”都返回 None；如果需要区分两者，用 "remark" in data 判断键是否存在。

### 5.2 默认值只在约定的情况下使用

Default（默认值）表示调用者没提供字段时，接口采用预先约定的值。例如列表查询没传 page 时使用 1。

| 场景 | 建议处理 | 为什么 |
| --- | --- | --- |
| 没传 page | 默认 1 | 符合接口约定 |
| 传 page=abc | 报错 | 传错了，不应悄悄回到第 1 页 |
| 传 page=0 | 报错 | 类型可转换，但超出范围 |
| 传 page= 空字符串 | 按契约决定；本例建议报错 | 与完全没传不是同一情况 |
| 可选开关传 false | 保留 false | false 是合法值 |
| 金额允许 0，且传 0 | 保留 0 | 0 不等于缺失 |

不要用 value or 默认值 判断是否缺失，它会把 0、False、空字符串也替换掉。需要只对“没有这个键”设置默认值时，显式判断字段是否存在。

### 5.3 不同类型还有哪些常见规则

| 场景 | 要确认的规则 | 例子与预期 |
| --- | --- | --- |
| 必填文本 | 类型、空白、长度 | name=[] 拒绝；name="  甲  " 整理为 "甲" |
| 可选文本 | 缺失、null、空字符串、长度 | remark 不传可接受，remark=123 拒绝 |
| 整数 ID | 是否接受数字字符串、是否正整数、上限 | JSON 的 1 接受，1.5 和 true 拒绝；不能先 int() 再判断 |
| 查询参数 | URL 中的值通常是字符串 | page=2 要先检查格式，再转换成整数 |
| 金额、份额 | 数值类型、有限数、正负、精度及上限 | 不接受非有限数；买入份额需大于 0；不要随意截断多余小数 |
| 日期 | 字符串格式、日期真实存在、业务范围 | 2026-02-30 拒绝；是否允许未来日期按业务决定 |
| 枚举 | 先确认类型，再检查是否属于允许集合 | operation_type="buy" 接受，"unknown" 拒绝；数组也应返回参数错误 |
| 布尔开关 | 是否只允许 true/false | true 接受；字符串 "false" 不应直接 bool()，否则得到 True |
| 数组 | 是否为数组、长度、每个元素、重复项 | fund_ids=[1,2]；混入 "abc" 时指出错误元素 |
| 字段组合 | 两个字段之间的约束 | date_from 不得晚于 date_to |
| 条件必填 | 某个值出现时，另一个字段才必填 | 教学例：mode="range" 时必须提供起止日期 |
| 未知字段 | 拒绝还是忽略 | 把 name 拼成 nmae 时，明确报错比悄悄忽略更容易发现问题 |

这些是设计校验时的检查清单，不要求初学者这次全部实现。先写文本规则，再逐种增加其他类型，每增加一种都列出合法、缺失、错误类型、边界输入的预期。

### 5.4 创建和编辑不能直接套同一组“必填”

| 操作 | 没传 name | 传 name="" | 没传 remark |
| --- | --- | --- | --- |
| 创建 | 必填错误 | 非空错误 | 使用创建时约定，本练习省略该键 |
| 局部编辑 | 保持原名称 | 非空错误 | 保持原备注 |
| 整体替换 | 按接口要求检查必填 | 非空错误 | 按整体替换契约处理 |

局部编辑的关键是“没传就不改”。如果使用 data.get("remark")，随后无条件把结果写库，可能把原备注误清空。

PUT、PATCH 的具体语义以项目接口文档为准，不能因为用了某个 HTTP 方法就自行更改现有规则。下面的 partial=True 只演示局部编辑思路。

### 5.5 限定选项校验：一个字段只能填 a、b

这里的“可选值”指**可从给定选项里选择的值**，通常称为 Enum（枚举）或 Allowed Choices（允许选项）。它与第 5.1 节的“字段可不传”是两个不同维度，可以同时使用：

| 字段约定 | 没传 | 传 "a" 或 "b" | 传 "c" |
| --- | --- | --- | --- |
| mode 必填，值只能为 a、b | 报错 | 接受 | 报错 |
| mode 可不传，提供时只能为 a、b | 省略该字段 | 接受 | 报错 |

还要明确是否允许 null、空字符串，是否忽略大小写、是否去掉空格。本节采用：**不允许 null 或空字符串，区分大小写，不自动去空格**。因此 "A"、" a " 也不接受。需要不同规则时，应先在接口文档确认，不能默默替调用者改值。

1. **先写规则。** 教学字段 mode 是字符串，只允许 "a"、"b"。先明确规则，才能判断 "c" 是错误输入，避免它进入后面的分支处理。该字段仅用于练习，不新增到正式基金接口。

2. **把“是否提供”和“允许哪些值”分开检查。** 新建阅读练习文件 backend/learning_demos/choice_demo.py，复制以下完整代码。这里无需 Flask，也不连接数据库，便于只关注校验本身。

   validate_choice 是本例自定义的选项校验函数；choices 是调用者给定的允许值。required 控制是否必填。返回格式仍为“整理后的值、错误列表”，便于沿用第 6 节的错误收集方式。", ".join(choices) 将允许值连接为提示文字；print(...) 在终端显示结果；for 循环逐个演示不同输入。

   ```python
   def validate_choice(data, field, label, choices, *, required=True):
       if field not in data:
           if required:
               return None, [{"field": field, "message": f"{label}必填"}]
           return None, []

       value = data[field]
       if not isinstance(value, str):
           return None, [{"field": field, "message": f"{label}必须是字符串"}]

       if value not in choices:
           allowed_text = ", ".join(choices)
           return None, [{
               "field": field,
               "message": f"{label}只能选择：{allowed_text}",
           }]

       return value, []


   if __name__ == "__main__":
       for data in [
           {"mode": "a"},
           {"mode": "b"},
           {"mode": "c"},
           {"mode": ""},
           {"mode": None},
           {"mode": ["a"]},
           {},
       ]:
           value, details = validate_choice(
               data, "mode", "处理模式", ("a", "b"),
           )
           print(data, "=>", value, details)

       # 字段可不传，但传了仍要满足选项限制。
       value, details = validate_choice(
           {}, "mode", "处理模式", ("a", "b"), required=False,
       )
       print("可选字段未传 =>", value, details)
   ```

   先检查字符串类型，再检查是否属于允许选项。这样数组、对象会得到字段错误，而不会进入业务判断。如果 choices 使用集合，也能避免对数组、对象进行集合成员检查时发生类型异常。

3. **在终端观察每种输入。** 不只看合法值；还应对比“没传”和“传了非法值”，否则容易把可不传误写成不需要校验。

   执行目录：WSL 的 backend，虚拟环境已激活；文件按上一步保存后执行。

   ```bash
   cd /mnt/d/people/find_gold/backend
   python learning_demos/choice_demo.py
   ```

   预期结果：

   | 输入 | value | details |
   | --- | --- | --- |
   | {"mode": "a"} | "a" | [] |
   | {"mode": "b"} | "b" | [] |
   | {"mode": "c"} 或 {"mode": ""} | None | 非空，提示只能选择 a、b |
   | {"mode": null} 或 {"mode": ["a"]} | None | 非空，提示必须是字符串 |
   | {}，required=True | None | 非空，提示必填 |
   | {}，required=False | None | []；调用方省略该字段，不能无条件写入 None |

   表格使用 JSON 的 null 表示请求输入，Python 文件中对应 None。这些是供学习者核对的预期，本轮没有运行该脚本。

4. **把同一方法用于业务字段。** 如果将来给操作记录模块复用，调用时改字段名、中文名和选项即可：

   阅读用调用片段，位置：backend/app/routes/operations.py 的字段校验处；本轮不修改该文件。validate_choice 将来若移动到 app/utils/validators.py，需先在该模块导入。

   ```python
   value, errors = validate_choice(
       data, "operation_type", "操作类型",
       ("buy", "sell", "dividend_cash"),
   )
   details.extend(errors)
   if not errors:
       cleaned["operation_type"] = value
   ```

   这个片段假设 data 已是字典、details 和 cleaned 已初始化；只能嵌入现有字段校验流程，不是完整路由。后续计算只在整个 details 为空时继续。此处实际允许三个业务选项，a、b 只是理解规则的教学代号。

常见错误是写成“如果是 a 做一件事，否则按 b 处理”。这样 c、null 都可能被误当成 b。必须先确认输入是允许值，再按合法选项分支；对于未被覆盖的值，应拒绝或显式报告异常，而不是无条件套用另一个选项。

## 6. 通用扩展方法：从字段规则到项目代码

第 6.1–6.6 节是可选的复用练习，预计 75–105 分钟：比较职责与规则约 35 分钟，阅读扩展代码约 15 分钟，替换 demo 并手动请求约 25–55 分钟。先完成前面的基础 demo，再做本节，不需要一次引入完整校验框架。

### 6.1 先看职责分开前后：同一条规则，处理结果不变

这里的“分开”指**把检查输入的代码与使用合法数据的代码放进职责明确的函数**。两者仍然都要写代码，并不是把校验从代码里删掉，也不是额外重复校验一遍。

下面只取 name 一个字段，对比“名称必须为非空字符串，去空格后最多 100 个字符”这组相同规则。JSON 对象的检查已在路由入口完成，所以两个版本都以 data 是字典为前提。

**阅读用对比片段，位置：backend/learning_demos/validation_demo.py；不要求替换原 demo。** 为减少干扰，不涉及路由、数据库和 HTTP。这些函数只演示计算预览内容，并返回“结果、错误列表”。

版本 A：校验和后续预览处理都在一个函数里。规则正确时，这种写法可以工作。

```python
def make_name_preview(data):
    name = data.get("name")
    if not isinstance(name, str):
        return None, [{"field": "name", "message": "基金名称必须是字符串"}]

    name = name.strip()
    if not name:
        return None, [{"field": "name", "message": "基金名称不能为空"}]
    if len(name) > 100:
        return None, [{"field": "name", "message": "基金名称不能超过100个字符"}]

    # 从这里开始使用合法名称，生成预览内容。
    return {"name": name, "preview_text": f"即将创建基金：{name}"}, []
```

版本 B：把相同的字段规则提取出来，后续处理只接收校验结果。

```python
def validate_name(data):
    name = data.get("name")
    if not isinstance(name, str):
        return None, [{"field": "name", "message": "基金名称必须是字符串"}]

    name = name.strip()
    if not name:
        return None, [{"field": "name", "message": "基金名称不能为空"}]
    if len(name) > 100:
        return None, [{"field": "name", "message": "基金名称不能超过100个字符"}]

    return name, []


def make_name_preview(data):
    name, details = validate_name(data)
    if details:
        return None, details

    return {"name": name, "preview_text": f"即将创建基金：{name}"}, []
```

validate_name 是新提取的校验函数；make_name_preview 负责组织预览内容。版本 B 的整个代码块替代版本 A，两种版本不用同时复制。

| 相同输入 | 两个版本都应返回什么 |
| --- | --- |
| {"name": " 示例基金 "} | 结果包含 name="示例基金"、preview_text="即将创建基金：示例基金"，错误为空 |
| {"name": ""} | 结果为 None，错误指出名称不能为空 |
| {"name": 123} | 结果为 None，错误指出必须是字符串 |
| name 为 101 个字符 | 结果为 None，错误指出不能超过 100 个字符 |

这里没有新增规则，也没有改变提示。变化是阅读和修改的位置：要改名称约束，查看 validate_name；要改预览内容，查看 make_name_preview。以后处理编辑请求的后端代码也需要名称规则时，可以调用 validate_name；浏览器前端不能直接调用这个 Python 函数，前后端仍分别按同一契约实现。

**“提取函数”与“增加可选备注、拒绝未知字段”是两件事。** 上面对比只改变结构；后面第 6.2–6.4 节会有明确的教学规则扩展，并列出响应变化。正式项目也应分别说明结构调整与规则变更，避免让学习者以为每次拆函数都必须改接口行为。


### 6.2 先做一张规则表，再写 if

假设要扩展练习中的基金预览，加入可选备注：

| 字段 | 创建必填 | 允许 null | 允许去空格后为空 | 最大长度 | 缺失时 |
| --- | --- | --- | --- | --- | --- |
| name | 是 | 否 | 否 | 100 | 创建报错；局部编辑省略 |
| fund_code | 是 | 否 | 否 | 20 | 创建报错；局部编辑省略 |
| remark | 否 | 是 | 是 | 255 | 省略，不填入 cleaned |

这张表决定代码，不应先复制一组 if 再猜它适合哪些字段。特别注意：remark 只属于教学示例，当前正式基金接口没有因此增加字段或数据库列。

### 6.3 提取一个职责明确的文本校验函数

这一小节提取文本规则，并明确增加可选备注和未知字段检查。原有名称、代码约束保持含义一致，错误文案细化；新增行为列在代码后。新函数 validate_text_field 检查一个文本字段，返回“整理后的值、该字段的错误列表”；它不读取 request、不访问数据库、不生成 HTTP 响应，因此别的接口也能调用。

关键字参数 required、nullable、allow_blank 分别对应必填、允许 null、允许空字符串。调用时写出参数名，便于新手对照规则表。errors.extend(...) 把一个错误列表合并到另一个列表；set（集合）保存允许的字段名，用于判断是否包含未知字段。

**修改位置：backend/learning_demos/validation_demo.py。** 保留原来的 import、app、validation_error、preview_fund 和启动代码，把原 validate_fund 函数替换成下面两个函数。这样路由调用方式不变，不会出现只展示片段却不知道接在哪里的问题。

```python
def validate_text_field(
    data, field, label, *,
    required=False, nullable=False, allow_blank=False, max_length=100,
):
    if field not in data:
        if required:
            return None, [{"field": field, "message": f"{label}必填"}]
        return None, []

    value = data[field]
    if value is None:
        if nullable:
            return None, []
        return None, [{"field": field, "message": f"{label}不能为null"}]

    if not isinstance(value, str):
        return None, [{"field": field, "message": f"{label}必须是字符串"}]

    value = value.strip()
    if not allow_blank and not value:
        return None, [{"field": field, "message": f"{label}不能为空"}]
    if len(value) > max_length:
        return None, [{
            "field": field, "message": f"{label}不能超过{max_length}个字符",
        }]
    return value, []


def validate_fund(data, partial=False):
    cleaned = {}
    details = []
    allowed_fields = {"name", "fund_code", "remark"}

    for field in data:
        if field not in allowed_fields:
            details.append({"field": field, "message": "不支持的字段"})

    # partial=False 用于创建；True 用于局部编辑的校验演示。
    name, errors = validate_text_field(
        data, "name", "基金名称", required=not partial, max_length=100,
    )
    details.extend(errors)
    if "name" in data and not errors:
        cleaned["name"] = name

    fund_code, errors = validate_text_field(
        data, "fund_code", "基金代码", required=not partial, max_length=20,
    )
    details.extend(errors)
    if "fund_code" in data and not errors:
        cleaned["fund_code"] = fund_code

    remark, errors = validate_text_field(
        data, "remark", "备注",
        nullable=True, allow_blank=True, max_length=255,
    )
    details.extend(errors)
    if "remark" in data and not errors:
        cleaned["remark"] = remark

    if partial and not cleaned and not details:
        details.append({"field": "body", "message": "至少提供一个可修改字段"})

    return cleaned, details
```

* 表示其后的参数只能通过参数名传入，例如 required=True，避免记错布尔参数的顺序。not partial 表示创建时要求必填、局部编辑时允许不传。

函数对“缺失且可选”以及“显式 null”都可能返回 None，但调用方用 field in data 决定是否加入 cleaned，所以最终仍保留两种状态的区别。只要 details 非空，整个请求就应被拒绝，不能把部分 cleaned 写库。

新增 remark 后，预览成功响应的 data 可能额外包含 remark（字符串或 null）；不传则不包含该键。未知字段现在会返回 400，基础版会忽略它们；因此基础版发送 remark=123 不会验证备注，必须先完成本节替换。基础 demo 第 4 节的缺 name 示例会改为“基金名称必填”，类型错误会改为“基金代码必须是字符串”；成功与其他基础请求的预期不变。这些仅是本节练习的契约变化。

### 6.4 用具体输入检查可选字段与扩展结果

保存文件后，在启动终端按 Ctrl+C 停止旧 demo，再重新运行；debug=False 不会自动加载修改。

执行目录：WSL 的 backend，虚拟环境已激活。

```bash
cd /mnt/d/people/find_gold/backend
python learning_demos/validation_demo.py
```

另开 WSL 终端，执行目录同上：

```bash
cd /mnt/d/people/find_gold/backend

# 200：data 只有 name 和 fund_code，没有 remark。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001"}'

# 200：data.remark 为 null。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":null}'

# 200：data.remark 为 ""。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":"   "}'

# 400：remark 必须是字符串。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":123}'

# 400：指出 nmae 是未知字段，同时指出 name 必填。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"nmae":"示例基金","fund_code":"000001"}'
```

局部编辑不额外增加 HTTP 接口，先对照函数理解以下结果：

| 调用 | cleaned | details |
| --- | --- | --- |
| validate_fund({"name": " 新名称 "}, partial=True) | {"name": "新名称"} | []；后续只改名称 |
| validate_fund({"remark": None}, partial=True) | {"remark": None} | []；表示显式清空备注 |
| validate_fund({"remark": ""}, partial=True) | {"remark": ""} | []；表示设置为空字符串 |
| validate_fund({}, partial=True) | {} | 非空；要求至少提供一个字段 |
| validate_fund({"name": ""}, partial=True) | {} | 非空；允许不传不代表允许传空 |

这些是依据代码说明的预期，未在当前项目运行接口验收。

### 6.5 怎样迁移到现有项目

下面是未来改造的方法，本篇只修改文档。先用正式接口文档核对规则，再一次处理一个模块。

1. **把共用函数放到明确的位置。** 未来新建 backend/app/utils/validators.py，仅放 validate_text_field 等不依赖 Flask 的基础函数。原因是名称、板块、备注都可能需要相同的文本检查；如果每个路由各复制一份，修复长度判断时容易漏改。

2. **字段组合保留在所属模块。** 未来修改 backend/app/routes/funds.py 的 parse_fund_payload：继续负责检查 JSON 对象，调用共用文本函数，收集 details，并复用已有 error() 返回错误。基金只声明 name、fund_code 两项正式规则，不加入练习 remark。原因是字段是否必填、最大长度属于具体接口契约，不能写死在通用函数中。

3. **只让合法数据继续流转。** parse_fund_payload 返回整理后的字典与错误响应；路由已有“有错误就提前返回”的模式可保留。新增、编辑共用字段规则，但是否允许缺字段必须分别核对。否则可能把整体编辑无意改成局部编辑。

4. **将业务检查留在业务处理处。** 基金代码是否重复、博主是否存在仍需查询数据，不塞进文本校验函数。原因是通用文本函数只判断输入形状和内容，混入数据库查询会让所有调用者都依赖数据库。

迁移后的调用关系是：

```text
路由收到请求
  → parse_fund_payload：解析 JSON 对象
  → validate_text_field：检查字段，返回整理值和错误
  → 有错误：error() 返回 400
  → 没错误：使用整理后的 payload 做重复检查和写入
  → success() 返回结果
```

### 6.6 举一反三：新增一个字段或一种类型

假设以后要校验博主的 sector：

1. 先核对接口约定：字符串、必填、不允许 null、去空格后非空、最大 50。
2. 在博主所属校验函数中，调用 validate_text_field(data, "sector", "所属板块", required=True, max_length=50)。
3. 将返回的错误加入 details，合法值放入 payload；路由和响应格式不需要另起一套。
4. 手动比较未传、null、空白、合法文本、51 个字符五种情况，按规则表核对预期。

这里增加的是一条字段规则，通用函数本身无需修改。

如果以后增加整数、日期校验，则分别编写 validate_positive_int、validate_date 一类函数，并沿用“整理值 + 错误列表”的返回方式。先明确输入类型与边界，再实现；不要让 validate_text_field 开始承担整数转换、日期解析和数据库查询。

这里只是展示扩展方向，并非要求一次实现所有字段类型。对字段间约束，在单字段检查都通过后再判断。例如起止日期都已成功解析，才比较开始日期是否晚于结束日期，避免用无效值继续比较。

不需要立刻做“传入规则配置就自动校验所有类型”的框架。先复用已重复且含义一致的规则，接口自己的差异保留在模块里，初学者更容易理解和定位错误。

### 6.7 常见命名：看到名字，先判断它负责哪件事

这里介绍的是常见约定，帮助你读懂别人的代码；名字本身不会执行校验。现有项目已经有可理解的命名时，不需要为了统一后缀一次性重命名所有文件。

| 常见名称 | 中文含义与用途 | 例子 |
| --- | --- | --- |
| validate_xxx | 校验某个值或一组输入；应说明失败返回错误还是抛异常 | validate_text_field、validate_fund |
| parse_xxx | 解析输入，可能包含格式转换；是否兼带校验要看实现 | parse_snapshot_date、parse_fund_payload |
| is_xxx | 通常只回答是否满足条件，返回 True/False | is_valid_fund_code；仅布尔值不足以说明哪个字段错了 |
| normalize_xxx | 按约定整理值，不表示已完成所有校验 | normalize_name 去首尾空格 |
| serialize_xxx | 将内部数据转换为响应需要的结构 | serialize_fund；不等于校验请求参数 |
| validators.py | 存放可以复用的校验函数的文件 | app/utils/validators.py |
| XxxSchema | 描述数据结构与约束的类名惯例 | FundCreateSchema、FundUpdateSchema |
| XxxRequest / XxxResponse | 从输入、输出用途命名数据类或模型 | FundCreateRequest、FundResponse |
| ValidationError | 校验失败的异常名称；具体类型由使用的库决定 | Pydantic 的 ValidationError |

函数和文件通常用小写加下划线，例如 validate_fund；类名通常把每个单词首字母大写，例如 FundCreateSchema。这是命名风格，不会自动增加“必填”“允许 null”等规则。

Schema（数据结构及约束描述）可以理解为一份写成代码的“字段规则表”。FundCreateSchema 表示创建基金的输入约束，FundUpdateSchema 表示更新基金的输入约束；创建与更新可能规则不同，因此名称中带用途更容易看懂。Update 并不自动代表“允许所有字段不传”，仍要看类里实际声明的规则。

注意同名概念：本项目 database/schema.sql 是数据库建表定义；请求校验中的 Schema 描述输入数据；JSON Schema 是一种描述 JSON 结构的标准格式。它们有联系，但不是同一个文件或同一层职责。

### 6.8 认识 Pydantic：把部分 if 规则声明在类里

这一小节是选读，预计阅读 15–25 分钟，用于认识另一种写法，不是本次必须执行的新任务。前面的手写函数 demo 无需安装它；也不要求现在修改项目依赖。

Pydantic（数据校验库）可以根据类中的字段声明检查数据。它常用 BaseModel 的子类描述输入；团队可以把类命名为 FundCreateSchema，也可以用 FundCreateRequest 等名称。**Pydantic 不要求类名必须以 Schema 结尾。** [模型官方说明](https://docs.pydantic.dev/latest/concepts/models/)

下面只举“mode 限定选项 + 可选备注”的例子，帮助你将类声明与前面的规则对应。它不是第 6.4 节基金预览的替换实现：字段不同，也没有去空格规则，不能直接整段搬进正式基金接口。

阅读用文件位置：backend/learning_demos/pydantic_naming_example.py（选读示意，不要求创建）。示例针对 Pydantic 2.x，语法需 Python 3.10 及以上；当前项目 requirements.txt 未列入 Pydantic，直接在现有环境运行可能提示缺少模块。本轮不会安装依赖。

先认识代码里的名称：

| 名称或语法 | 作用 |
| --- | --- |
| class ChoicePreviewSchema(BaseModel) | 创建继承 BaseModel 的校验模型，继承使该类具备库提供的校验方法 |
| 字段名: 类型 | 类型注解，告诉 Pydantic 该字段需要哪种数据；单写普通 Python 注解并不会自动校验 |
| Literal["a", "b"] | typing 提供的限定值声明，这里只允许这两个字符串 |
| str \| None | 表示允许字符串或 None；是否可以不传还取决于默认值 |
| Field(default=None, max_length=255) | 声明省略时默认 None，并限制提供的字符串最大长度 |
| ConfigDict(strict=True, extra="forbid") | 严格检查类型、拒绝未知字段；避免未声明的输入被忽略 |
| model_validate(data) | 根据模型规则检查字典，成功返回模型对象，失败抛出 ValidationError |
| model_dump(exclude_unset=True) | 转为字典，并省略调用者没提供的字段，用于保留“没传”和“传 null”的区别 |
| try / except ValidationError | 尝试校验，只处理这个已知的校验失败；本例打印结果，不做 HTTP 响应 |

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ChoicePreviewSchema(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    mode: Literal["a", "b"]
    remark: str | None = Field(default=None, max_length=255)


if __name__ == "__main__":
    for data in [
        {"mode": "a"},
        {"mode": "b", "remark": None},
        {"mode": "a", "remark": ""},
        {"mode": "c"},
        {"mode": "a", "remark": 123},
        {},
    ]:
        try:
            result = ChoicePreviewSchema.model_validate(data)
        except ValidationError:
            print("校验失败")
        else:
            print(result.model_dump(exclude_unset=True))
```

else 是 try 对应的成功分支：没有抛出异常才执行。预期前三项分别得到 {"mode": "a"}、{"mode": "b", "remark": None}、{"mode": "a", "remark": ""}；后三项打印“校验失败”。这是阅读预期，未运行该第三方库示例。

mode 没有默认值，因此必填；remark 的类型允许 None，且显式给了默认值，所以可不传。单写 remark: str | None 而不提供默认值，在 Pydantic 2.x 中仍需要提供该字段。[字段与默认值官方说明](https://docs.pydantic.dev/latest/concepts/fields/)

默认情况下，Pydantic 对某些类型会尝试转换输入，例如把数字字符串转换成整数；是否启用严格模式，要与原接口接受的输入一致，不能以为换成类就自然保持原行为。[严格模式官方说明](https://docs.pydantic.dev/latest/concepts/strict_mode/)

两种写法的共同点是“先定义规则，校验通过才处理业务”。手写函数由你写 if、收集错误；Pydantic 由模型声明和校验器执行规则，失败通过异常表达。它仍然不会自动查询基金是否存在，也不会自动生成本项目的中文 message、details 和 HTTP 400 响应。若未来接入 Flask，需在输入边界专门处理 ValidationError 并转换为约定的字段错误，不能让它落进下一篇的未知异常兜底而变成 500。

先读懂手写版，再决定是否使用库。选用类、函数或某种后缀，都应服务于清楚表达规则和减少重复。

### 6.9 完整对照：用 Pydantic 写同一个 Flask 预览接口

本节为可选练习，预计 75–105 分钟：对照字段约束约 15 分钟，阅读与保存代码约 30–40 分钟，安装学习依赖、启动及手动请求约 30–50 分钟。完成手写版后再做，不要求一起改正式接口。

前一节只用 mode 认识类的写法。**这一节回到第 6.3–6.4 节的基金扩展版**，使用完全相同的字段：name、fund_code、可选 remark。这样可以拿相同请求对照，不需要把选项示例的 mode 混进来。

#### 先对齐规则，避免换库时悄悄改变行为

| 规则 | 手写扩展版 | 本节 Pydantic 版 |
| --- | --- | --- |
| name 必填、字符串、去空格后非空、最多 100 | validate_text_field 的参数 | str、Field 长度约束、字段整理器 |
| fund_code 必填、字符串、去空格后非空、最多 20 | 同上 | 同上 |
| remark 可不传、允许 null、允许去空格后为空、最多 255 | nullable、allow_blank、长度参数 | str 或 None、默认 None、只限制最大长度 |
| 未知字段拒绝 | allowed_fields 检查 | extra="forbid" |
| 缺失 remark 不输出 | field in data 决定是否放进 cleaned | model_dump(exclude_unset=True) |
| 错误返回 400 和统一错误信封 | 收集 details 后返回错误 | 捕获 ValidationError、转换 details 后调用项目 error() |

这里只对照创建预览，不实现 partial=True 的局部编辑；不能把本节模型直接当成更新模型，否则仍会要求 name、fund_code 必填。

#### 按顺序准备并运行

1. **准备学习依赖。** 准备独立的 WSL 学习环境，确认 Python 版本并安装项目已有依赖及 Pydantic 2.x。这样不会改变原有虚拟环境。需要这一步，是因为模型方法和装饰器来自第三方库；只复制代码而不准备依赖会导入失败。

   执行目录：WSL 的 backend。

   ```bash
   cd /mnt/d/people/find_gold/backend
   python3 -m venv /tmp/find-gold-pydantic-demo-venv
   source /tmp/find-gold-pydantic-demo-venv/bin/activate
   python --version
   python -m pip install -r requirements.txt 'pydantic>=2,<3'
   python -m pip show pydantic
   mkdir -p learning_demos
   ```

   venv 是 Python 的虚拟环境工具。若该临时路径已存在，先确认其用途或换一个未使用的路径，不覆盖其他工作环境。若缺少 venv 或无法下载依赖，先反馈环境问题，不要求本节修改项目依赖。

   Python 需为 3.10 或以上。虚拟环境位置按实际调整；项目依赖缺失时先按原项目环境步骤补齐，不要求本节重新建库或启动数据库。本例复用项目响应函数，因此也需要其所在 app 包可正常导入。安装命令供学习者按需执行，本轮不实际安装，也不改 requirements.txt。

2. **先认识新增的两处机制。** 否则代码虽然能复制，容易分不清规则执行和错误响应转换各在哪里。

   | 名称 | 作用与必要性 |
   | --- | --- |
   | @field_validator(..., mode="before") | 在字段类型和长度约束执行前处理原输入；本例只对字符串 strip，保证先去空格再判断长度 |
   | @classmethod、cls | 将函数声明为类方法，cls 指当前类；按库的装饰器写法使用，不需要手动传 cls |
   | ValidationError.errors() | 获取各字段的失败原因列表，供转换为本项目 details |
   | 错误项的 loc、type、input、ctx | 分别描述错误位置、错误类型、输入值和约束上下文；本例仅在服务端读取，不原样返回 |
   | from app.utils.responses import error, success | 复用本项目实际的响应函数，而不是另写一套错误信封 |

   before 整理器不会把数字强行转成字符串；123 原样进入严格类型校验后会被拒绝。模型的职责是判定输入，错误转换函数的职责是把库的错误变成项目需要的中文 field、message，两者不是重复校验。[字段校验器说明](https://docs.pydantic.dev/latest/concepts/validators/)、[错误结构说明](https://docs.pydantic.dev/latest/errors/errors/)

3. **新建完整示例文件。** 文件位置：backend/learning_demos/pydantic_flask_demo.py。它创建独立 Flask 应用，监听 5003；不调用项目 create_app，不在练习实例上注册正式业务路由，不连接数据库。导入 app.utils.responses 仍会执行 app 包的初始化文件并加载相关模块，因此独立环境也需要已有项目依赖；“加载模块”与“调用路由执行查询”是两回事。使用独立端口，便于同时保留 5001 的手写版进行对照。

   ```python
   from flask import Flask, request
   from pydantic import (
       BaseModel, ConfigDict, Field, ValidationError, field_validator,
   )

   from app.utils.responses import error, success

   app = Flask(__name__)


   class FundCreateSchema(BaseModel):
       model_config = ConfigDict(strict=True, extra="forbid")

       name: str = Field(min_length=1, max_length=100)
       fund_code: str = Field(min_length=1, max_length=20)
       remark: str | None = Field(default=None, max_length=255)

       @field_validator("name", "fund_code", "remark", mode="before")
       @classmethod
       def strip_text(cls, value):
           if isinstance(value, str):
               return value.strip()
           return value


   def to_validation_details(exc):
       labels = {
           "name": "基金名称",
           "fund_code": "基金代码",
           "remark": "备注",
       }
       details = []

       for item in exc.errors():
           field = str(item["loc"][0])
           label = labels.get(field, field)
           error_type = item["type"]

           if error_type == "missing":
               message = f"{label}必填"
           elif error_type == "string_type":
               if item.get("input") is None:
                   message = f"{label}不能为null"
               else:
                   message = f"{label}必须是字符串"
           elif error_type == "string_too_short":
               message = f"{label}不能为空"
           elif error_type == "string_too_long":
               max_length = item["ctx"]["max_length"]
               message = f"{label}不能超过{max_length}个字符"
           elif error_type == "extra_forbidden":
               message = "不支持的字段"
           else:
               message = f"{label}不符合要求"

           # 不返回库错误里的 input、ctx 或内部文档 URL。
           details.append({"field": field, "message": message})

       return details


   @app.post("/api/v1/demo/funds/preview")
   def preview_fund():
       if not request.is_json:
           return error(
               code="VALIDATION_ERROR",
               message="参数校验失败",
               details=[{
                   "field": "body",
                   "message": "Content-Type 必须是 application/json",
               }],
               http_status=400,
           )

       data = request.get_json(silent=True)
       if not isinstance(data, dict):
           return error(
               code="VALIDATION_ERROR",
               message="参数校验失败",
               details=[{
                   "field": "body",
                   "message": "请求体必须是合法的 JSON 对象",
               }],
               http_status=400,
           )

       # 这里只捕获输入校验失败，不把后续业务异常伪装为参数错误。
       try:
           payload = FundCreateSchema.model_validate(data)
       except ValidationError as exc:
           return error(
               code="VALIDATION_ERROR",
               message="参数校验失败",
               details=to_validation_details(exc),
               http_status=400,
           )

       cleaned = payload.model_dump(exclude_unset=True)

       # 正式创建仍需在此之后做重复性等业务检查。
       # 本例仅返回预览，不写数据库。
       return success(data=cleaned)


   if __name__ == "__main__":
       app.run(host="127.0.0.1", port=5003, debug=False)
   ```

   to_validation_details 是本例自定义的错误转换函数。这里的 loc 只取第一个位置，因为模型只有平铺字段；将来出现嵌套对象或数组时，应完整处理错误路径，不能直接套用。本例映射覆盖这三个文本字段的常见错误，新增其他类型时还要补对应错误文案。多个字段同时错时，错误列表的顺序可能与手写版不同，应对照字段和原因。

   注意 remark=None 是合法值，不会生成 string_type 错误；同样的 None 用在必填的 name 上才会返回“不能为null”。未知字段也没有放到 cleaned，整个请求会先被拒绝。

4. **从 backend 启动模块。** 执行目录决定 Python 能否找到 app 包。这里使用 -m 按模块启动，避免直接运行子目录文件时找不到项目根包；无需修改 Python 路径或正式启动入口。

   执行目录：WSL 的 backend，虚拟环境已激活。

   ```bash
   cd /mnt/d/people/find_gold/backend
   python -m learning_demos.pydantic_flask_demo
   ```

   在当前目录下，Python 可以找到 learning_demos 文件夹中的模块；本例不要求在练习文件夹内新建 __init__.py。保留启动终端，再开一个 WSL 终端发送请求。

#### 用相同请求对照手写版

接口名称：Pydantic 基金录入预览 / pydantic_fund_preview。
方法与路径：POST /api/v1/demo/funds/preview，练习端口为 5003。
请求头：Content-Type: application/json；无需认证。
请求字段及业务规则：沿用本节第一张规则表。name、fund_code 为必填字符串；remark 可省略，提供时为字符串或 null；未知字段拒绝。
关联接口：不与正式接口联动，可与 5001 的手写扩展版对照。
成功：HTTP 200，code 为整数 0，message 为字符串 ok，data 含 name、fund_code；remark 仅在请求提供时包含，类型为字符串或 null。
失败：HTTP 400，code 为字符串 VALIDATION_ERROR，message 为字符串，details 为字段错误数组，每项含字符串 field、message。

执行目录：WSL 的 backend；手写版需先完成第 6.3 节替换，并按第 6.4 节启动。

```bash
cd /mnt/d/people/find_gold/backend

# 200：name 为“示例基金”，fund_code 保留前导零，remark 不出现。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":" 示例基金 ","fund_code":"000001"}'

# 对照手写扩展版，同一个请求应得到相同含义的成功结果。
curl -i http://127.0.0.1:5001/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":" 示例基金 ","fund_code":"000001"}'

# 200：显式传 null，data.remark 为 null。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":null}'

# 200：只含空格的备注整理为 ""。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":"   "}'

# 400：缺少 name。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"fund_code":"000001"}'

# 400：基金代码类型错误，不把数字 1 转成字符串。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":1}'

# 400：备注类型错误。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"示例基金","fund_code":"000001","remark":123}'

# 400：名称去空格后为空。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"name":"   ","fund_code":"000001"}'

# 400：未知字段；details 同时指出 nmae 不支持和 name 必填。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{"nmae":"示例基金","fund_code":"000001"}'

# 400：非法 JSON，还没进入 Schema 就由请求检查拒绝。
curl -i http://127.0.0.1:5003/api/v1/demo/funds/preview -H 'Content-Type: application/json' -d '{'
```

成功响应：

```json
{"code":0,"message":"ok","data":{"name":"示例基金","fund_code":"000001"}}
```

缺少 name、fund_code 类型错误、remark 类型错误，分别对应以下 HTTP 400 响应：

```json
{"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"name","message":"基金名称必填"}]}
```

```json
{"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"fund_code","message":"基金代码必须是字符串"}]}
```

```json
{"code":"VALIDATION_ERROR","message":"参数校验失败","details":[{"field":"remark","message":"备注必须是字符串"}]}
```

可以把任意一条 5003 请求改发 5001，继续对照手写扩展版；不是基础版。上限边界也应按相同规则理解：去空格后的名称 100 字符接受、101 拒绝；代码 20 接受、21 拒绝；备注 255 接受、256 拒绝。代码和示例响应为阅读与手动练习预期，本轮未运行服务、未安装 Pydantic、未执行接口验收。

#### 从调用关系看两种写法

| 处理步骤 | 手写扩展版 | Pydantic Flask 版 |
| --- | --- | --- |
| 读取请求并确认 JSON 对象 | 路由入口判断 | 保留相同入口判断 |
| 执行输入规则 | validate_fund 调用 validate_text_field | FundCreateSchema.model_validate(data) |
| 校验失败 | details 非空，提前返回错误 | 抛 ValidationError，局部捕获并转为 details |
| 使用合法输入 | 直接使用 cleaned | 从模型导出 cleaned，省略未提供的 remark |
| 业务状态检查 | 正式业务仍需自行执行 | 同样需要；Schema 不会代替 |
| 生成响应 | 约定的成功/错误信封 | 调用项目 success()/error() 实际生成信封 |

为什么不能直接 return exc.errors()：库的错误字段名、默认英文提示、原输入等都不是项目对外约定。为什么不把整个路由都放进 except ValidationError：只在输入边界处理已知校验失败，后续业务错误应按业务分类处理，内部故障交给异常处理和日志，不能都当成 400。

#### 常见卡点

| 现象 | 原因与排查 |
| --- | --- |
| No module named pydantic | 在当前激活环境执行 python -m pip show pydantic，确认安装到同一个 Python |
| No module named app | 在 backend 执行 pwd，按文中的 python -m 方式启动，不从 learning_demos 内直接启动 |
| 无法导入 field_validator 或没有 model_validate | 执行 python -m pip show pydantic，确认是 2.x；不要混用 1.x 示例 |
| 修改代码后结果没变 | debug=False 不自动重载，先 Ctrl+C 停止对应 demo 再重新启动 |
| 5001 接受错误备注，5003 却拒绝 | 5001 可能仍是基础版，核对是否按第 6.3 节替换并重启 |


### 6.10 对照场景、代码和预期时，先确认是哪一个版本

以下是依据代码逐项核对的预期，用于手动练习，不是已执行的验收结果。除“无 Content-Type、非法 JSON、未知字段”等特定场景外，均假定其他字段合法，且 name、fund_code 已按需要提供。

| 输入场景 | 基础手写版（第 4 节，5001） | 扩展手写版（第 6.3 节，5001） | 完整 Pydantic 版（第 6.9 节，5003） |
| --- | --- | --- | --- |
| name 为 " 示例基金 " | 200，整理为 "示例基金" | 相同 | 相同 |
| name 缺失 | 400，提示必须是字符串且不能为空 | 400，提示必填 | 与扩展手写版一致 |
| name 为 null | 400，提示必须是字符串且不能为空 | 400，提示不能为null | 与扩展手写版一致 |
| name 为数组 | 400，提示必须是字符串且不能为空 | 400，提示必须是字符串 | 与扩展手写版一致 |
| name 为全空格 | 400，提示不能为空 | 相同 | 相同 |
| 整理后 name 为 100 / 101 字符 | 分别 200 / 400 | 相同 | 相同 |
| 整理后 fund_code 为 20 / 21 字符 | 分别 200 / 400 | 相同 | 相同 |
| 不传 remark | 200，data 不包含 remark | 相同 | 相同 |
| remark 为 null / 空串 / 全空格 | 200，但忽略 remark，不返回该字段 | 200，分别保留 null / "" / "" | 与扩展手写版一致 |
| remark 为数字 123 | 200，忽略该字段 | 400，备注必须是字符串 | 与扩展手写版一致 |
| 整理后 remark 为 255 / 256 字符 | 都忽略 remark | 分别 200 / 400 | 与扩展手写版一致 |
| 另有未知字段 other | 200，忽略 other | 400，不支持的字段 | 与扩展手写版一致 |
| name 拼成 nmae，未提供 name | 400，只报告缺失的 name | 400，报告 name 必填和 nmae 不支持 | 同样两项，顺序可不同 |
| Content-Type 不表示 JSON | 400，body 错误 | 相同 | 相同 |
| 非法 JSON，或 JSON 不是对象 | 400，body 错误 | 相同 | 相同 |

这里“相同”仅指该行明确列出的输入、处理与返回，不表示两个版本所有行为都相同。三版均不访问数据库：即使传入正式库中已存在的代码，也不会在这些预览 demo 中返回重复错误。第 1.2 节的 409 是正式创建业务场景，不能拿预览接口去验证。

第 6.8 节的 ChoicePreviewSchema 只讲 mode 和 remark 的命名与声明，不整理空格；它不是此表中的基金模型。第 5.5 节的 choice_demo.py 则是纯 Python 练习，没有 HTTP 状态码或接口响应。


## 7. 常见问题

| 现象 | 可能原因 | 排查与处理 |
| --- | --- | --- |
| ModuleNotFoundError: flask | 未激活环境，或该环境未安装 Flask | 在 backend 执行 python -m pip show Flask；确认激活目录；如确实缺依赖，执行 python -m pip install -r requirements.txt |
| curl 连接失败 | 服务未启动，或地址/端口写错 | 看启动终端；WSL 执行 ss -ltnp，核对 5001；不要随意终止其他服务 |
| 一直提示 JSON 对象错误 | 缺 Content-Type，或 JSON 引号错误 | 在 WSL 原样复制示例，JSON 字段和字符串使用双引号 |

## 8. 完成标准

- [ ] 能解释前端校验后，后端为什么还要校验。
- [ ] 合法请求返回 200，基金代码保留前导零。
- [ ] 缺字段、错误类型、空白名称返回 400，指出具体字段。
- [ ] 能指出代码在哪里拒绝非法 JSON、在哪里检查字段、在哪里开始处理合法数据。
- [ ] 能用买卖份额的例子解释：非法输入可能让计算结果错误，即使没有数据库操作或异常。
- [ ] 能区分可选字段的缺失、null、空字符串、错误类型，并解释默认值何时使用。
- [ ] 能为只允许 a、b 的字段编写选项校验，区分“字段可不传”与“值必须来自允许选项”。
- [ ] 能区分“规则漏检”和“代码需要提取”，解释路由里已有校验为什么也可能是正确的。
- [ ] 能指出校验函数与后续处理函数分别负责什么，说明提取前后哪些行为应保持不变。
- [ ] 能为另一个文本字段写出规则表，并复用 validate_text_field。
- [ ] 能解释局部编辑时为什么只处理请求中实际提供的字段。
- [ ] 选读后能说明 validate_xxx、parse_xxx、XxxSchema 的常见用途，知道 Schema 后缀是命名约定。
- [ ] 完成第 6.9 节后，能指出模型在哪调用、ValidationError 在哪转换成统一错误，以及业务检查还应在哪继续。

以上是供学习者执行的手动练习，不代表已在当前环境运行验收。
