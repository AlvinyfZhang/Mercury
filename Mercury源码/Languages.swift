import Foundation
let languages: [(String,String,String)] = [
    ("auto","自动",""), ("chi_sim","简体中文 + 英文","zh-Hans"), ("eng","英文","en-US"),
    ("chi_tra","繁体中文 + 英文","zh-Hant"), ("fra","法文","fr-FR"),("spa","西班牙文","es-ES"),
    ("rus","俄文","ru-RU"),("ara","阿拉伯文","ar-SA"),("por","葡萄牙文","pt-BR"),
    ("dan","丹麦文","da-DK"),("nld","荷兰文","nl-NL"),("nor","挪威文","nb-NO"),
    ("ell","希腊文",""),("fas","波斯文",""),("aze","阿塞拜疆文",""),
    ("bos","波斯尼亚文",""),("hrv","克罗地亚文",""),("isl","冰岛文",""),
    ("kir","吉尔吉斯文",""),("mkd","马其顿文",""),("mon","蒙古文（西里尔）",""),
    ("srp","塞尔维亚文",""),("srp_latn","塞尔维亚文（拉丁）",""),("tgk","塔吉克文",""),
    ("jpn","日文","ja-JP"),("kor","韩文","ko-KR"),("deu","德文","de-DE"),("ita","意大利文","it-IT")
]
func detectLanguage(_ url: URL) -> String {
    let name = url.deletingPathExtension().lastPathComponent
    let labels = ["中文本":"chi_sim","英文本":"eng","法文本":"fra","西文本":"spa","俄文本":"rus",
                  "葡文本":"por","丹麦文本":"dan","荷文本":"nld","挪文本":"nor","希文本":"ell",
                  "波斯文本":"fas","波什尼亚克文本":"bos","克罗地亚文本":"hrv","冰岛文本":"isl",
                  "吉文本":"kir","马其顿文本":"mkd","蒙文本":"mon","塞尔维亚文本":"srp","塔文本":"tgk"]
    if name.contains("_阿文本_") {return name.contains("阿塞拜疆") ? "aze" : "ara"}
    for (key,lang) in labels where name.contains("_"+key+"_") {return lang}
    return "auto"
}
