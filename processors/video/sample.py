"""Prepared excerpt from the timestamped P1 workplace communication transcript."""
URL = "https://www.bilibili.com/video/BV1cEQpBcE2i/?p=1"
TITLE = "职场英语：把含糊的请求问清楚（节选）"
DOMAIN = "职场英语"

def frame(caption, labels, active, linked=False):
    keys = ["request","interpret","confirm"]
    nodes = [{"id":keys[i],"label":label,"x":18+32*i,"y":50,"width":27,
              "tone":"focus" if i==active else "result" if i<active else "neutral"} for i,label in enumerate(labels)]
    edges = [{"source":keys[i],"target":keys[i+1]} for i in range(active)] if linked else []
    return {"caption":caption,"nodes":nodes,"edges":edges}

def section(time,title,paragraphs,word,meaning,demo,frames):
    return dict(time=time,title=title,paragraphs=paragraphs,terms=[dict(word=word,meaning=meaning)],demoTitle=demo,frames=frames)

SECTIONS = [
    section(388,"听到“帮我看一下”，先问对方期待什么",[
        "视频里的同事请 Anna 看一份文件。她答应本周晚些时候看，对方却希望现在就处理。两个人都以为任务说清楚了，实际上对时间和动作的理解都不同。",
        "这里的“看一下”起到了软化请求的作用。仅凭礼貌措辞推断紧急程度，很容易把自己的安排当成对方的预期。先确认要浏览、给反馈还是修改，再问何时需要。视频中 Anna 用一句 “Is this urgent?” 检查自己的判断。"],
        "软化请求","把要求说得更温和，降低命令感。措辞的温和程度本身不能告诉你事情有多急。","一句请求如何产生两种安排",
        [frame("同事开口，只说明希望 Anna 看文件。",["看一下文件","动作未明确","时限未明确"],0),
         frame("Anna 按自己的理解安排在本周稍晚，对方却在等立即处理。",["看一下文件","本周稍晚？","对方正在等"],1,True),
         frame("增加一个确认动作，先对齐时限，再排工作。",["看一下文件","询问紧急程度","确认后安排"],2,True)]),
    section(793,"自己发请求时，把时间写进同一句话",[
        "换到发起请求的一方。视频用发送文件为例：前半句客气地请同事发文件，后半句补上自己下午三点前就要用。礼貌表达照顾了对方的感受，具体时间给了对方排优先级的依据。",
        "复做时把自己的消息拆成两栏：要交付什么，以及截止时间。若只写了“方便时发给我”，第二栏仍然空着。补进真实需要的日期或时点，对方才有机会答应或提前说明冲突。"],
        "截止时间","交付最晚需要完成的时点。在这个例子里，下午三点是收件人需要拿到文件的时间。","给文件请求补全关键信息",
        [frame("先写交付物：对方知道要发什么。",["请求文件","时限空缺","难以排序"],0),
         frame("把需要使用文件的时点补上。",["请求文件","下午三点前","可估算时间"],1,True),
         frame("发送前复查，动作和时限现在都清楚。",["发送文件","三点前收到","确认或协商"],2,True)]),
    section(1235,"收到指令，用自己的话确认关键细节",[
        "没听清第二部分时，可以直接指出具体疑点，省去对方从头重讲的时间。视频接着示范：把自己理解的任务和星期五这个日期一起说出来，请对方确认。",
        "复述确认能让误会在开始动手前暴露。你可以用“我确认一下，你需要我在周五前完成这项工作，对吗？”这样的句式；如果对方纠正其中一项，就据此调整。读完可试着为手头一项真实任务写一句确认消息。"],
        "复述确认","用自己的话重述你理解的要求，给对方一个确认或纠正的机会。","从听到指令到对齐交付",
        [frame("先定位疑点，不必把整段要求重问一遍。",["收到指令","第二点不清楚","待确认"],0),
         frame("把自己的理解说出来，包含任务与日期。",["提具体问题","复述周五交付","等待回应"],1,True),
         frame("以对方的回复校正安排，再开始执行。",["任务","周五前","双方确认"],2,True)])
]
