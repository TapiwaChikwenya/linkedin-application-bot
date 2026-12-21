import math,constants,config,os,re,sys,time
from typing import List
from urllib.parse import parse_qs, quote, urlparse

from selenium.webdriver.firefox.options import Options

_NOT_SPLIT = re.compile(r"\s+NOT\s+", re.IGNORECASE)

def browserOptions():
    options = Options()
    firefoxProfileRootDir = config.firefoxProfileRootDir
    if(config.headless):
        options.add_argument("--headless")

    # Reuse the configured profile so an existing LinkedIn login is retained.
    # Incognito and Chromium-only arguments prevented this from working reliably.
    if firefoxProfileRootDir:
        options.add_argument("-profile")
        options.add_argument(firefoxProfileRootDir)

    return options

def safe_print(text: str) -> None:
    """Print without dropping lines the console code page cannot encode."""
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        payload = (str(text) + "\n").encode(encoding, errors="replace")
        buffer = getattr(sys.stdout, "buffer", None)
        if buffer is None:
            return
        buffer.write(payload)
        buffer.flush()


def _record(text: str, level: str = "info") -> None:
    try:
        from linkedin_easy_apply.runlog import event

        event(str(text), level=level)
    except Exception:  # noqa: BLE001 - console output must survive a log failure
        return


def prRed(prt):
    _record(str(prt), "error")
    safe_print(f"\033[91m{prt}\033[00m")

def prGreen(prt):
    _record(str(prt), "info")
    safe_print(f"\033[92m{prt}\033[00m")

def prYellow(prt):
    _record(str(prt), "info")
    safe_print(f"\033[93m{prt}\033[00m")

def getUrlDataFile():
    urlData = ""
    try:
        file = open('data/urlData.txt', 'r')
        urlData = file.readlines()
    except FileNotFoundError:
        text = "FileNotFound:urlData.txt file is not found. Please run ./data folder exists and check config.py values of yours. Then run the bot again"
        prRed(text)
    return urlData

def jobsToPages(numOfJobs: str) -> int:
    """Turn a LinkedIn results label into a page count.

    Accepts legacy labels such as ``1,234 jobs`` and semantic labels such as
    ``99+ results``. A bare integer is still treated as an already-computed
    page count.
    """
    text = (numOfJobs or "").strip()
    if " " not in text:
        return int(text)

    token = text.split(" ", 1)[0].replace(",", "")
    digits = token.rstrip("+")
    if not digits.isdigit():
        raise ValueError(numOfJobs)
    total_jobs = int(digits)
    per_page = constants.jobsPerPage or 1
    number_of_pages = math.ceil(total_jobs / per_page)
    if number_of_pages > 40:
        return 40
    return number_of_pages

def clean_search_term(text: str) -> str:
    return " ".join((text or "").replace('"', " ").split())


def phrase_search_term(text: str) -> str:
    """Quote multi-word terms so LinkedIn matches a phrase, not scattered tokens."""
    cleaned = clean_search_term(text)
    if not cleaned:
        return ""
    if " " in cleaned:
        return f'"{cleaned}"'
    return cleaned


def excluded_search_terms(titles: list[str] | None = None) -> list[str]:
    source = titles if titles is not None else getattr(config, "blackListTitles", [])
    seen: set[str] = set()
    terms: list[str] = []
    for item in source or []:
        term = phrase_search_term(str(item or ""))
        key = term.lower()
        if not term or key in seen:
            continue
        seen.add(key)
        terms.append(term)
    return terms


def search_keyword_query(keyword: str, excluded: list[str] | None = None) -> str:
    """Build a LinkedIn keywords value: quoted phrase plus NOT title-blacklist terms."""
    positive = phrase_search_term(keyword) or clean_search_term(keyword)
    if not positive:
        return ""
    positive_l = positive.lower()
    parts = [positive]
    for term in excluded_search_terms(excluded):
        bare = term.strip('"').lower()
        if not bare or bare in positive_l:
            continue
        parts.append("NOT " + term)
    return " ".join(parts)


def positive_search_keyword(raw: str) -> str:
    """Strip Boolean NOT tails and quotes for operator-facing logs."""
    head = _NOT_SPLIT.split(raw or "", maxsplit=1)[0].strip()
    if len(head) >= 2 and head[0] == '"' and head[-1] == '"':
        return head[1:-1]
    return head


def urlToKeywords(url: str) -> List[str]:
    query = parse_qs(urlparse(url).query)
    keyword = positive_search_keyword((query.get("keywords") or [""])[0])
    location = (query.get("location") or [""])[0]
    return [keyword, location]

def writeResults(text: str):
    """Rewrite today's audit file. A failed read must not truncate prior lines."""
    timeStr = time.strftime("%Y%m%d")
    fileName = "Applied Jobs DATA - " + timeStr + ".txt"
    os.makedirs("data", exist_ok=True)
    path = os.path.join("data", fileName)
    header = (
        "---- Applied Jobs Data ---- created at: " + timeStr + "\n"
        "---- Number | Job Title | Company | Location | Work Place | Posted Date | Applications | Result \n"
    )
    lines: List[str] = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as file:
                for line in file:
                    if "----" not in line:
                        lines.append(line)
        except (OSError, UnicodeDecodeError):
            # Keep the existing bytes. Append the new line instead of rewriting
            # the file from a failed read, which used to drop the day's history.
            with open(path, "a", encoding="utf-8") as fallback:
                fallback.write(text + "\n")
            return
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        handle.write(header)
        handle.writelines(lines)
        handle.write(text + "\n")
    os.replace(tmp_path, path)

def printInfoMes(bot:str):
    prYellow("ℹ️ " +bot+ " is starting soon... ")

def donate(self):
    prYellow('If you like the project, please support me so that i can make more such projects, thanks!')
    try:
        self.driver.get('https://commerce.coinbase.com/checkout/576ee011-ba40-47d5-9672-ef7ad29b1e6c')
    except Exception as e:
        prRed("Error in donate: " +str(e))

class LinkedinUrlGenerate:
    def generateUrlLinks(self):
        path = []
        for location in config.location:
            for keyword in config.keywords:
                    url = (
                        constants.linkJobUrl
                        + "?f_AL=true&keywords="
                        + quote(search_keyword_query(keyword))
                        + self.jobType()
                        + self.remote()
                        + self.checkJobLocation(location)
                        + self.jobExp()
                        + self.datePosted()
                        + self.salary()
                        + self.sortBy()
                    )
                    path.append(url)
        return path

    def checkJobLocation(self,job):
        jobLoc = "&location=" + quote(job)
        match job.casefold():
            case "asia":
                jobLoc += "&geoId=102393603"
            case "europe":
                jobLoc += "&geoId=100506914"
            case "northamerica":
                jobLoc += "&geoId=102221843&"
            case "southamerica":
                jobLoc +=  "&geoId=104514572"
            case "australia":
                jobLoc +=  "&geoId=101452733"
            case "africa":
                jobLoc += "&geoId=103537801"

        return jobLoc

    def jobExp(self):
        jobtExpArray = config.experienceLevels
        firstJobExp = jobtExpArray[0]
        jobExp = ""
        match firstJobExp:
            case "Internship":
                jobExp = "&f_E=1"
            case "Entry level":
                jobExp = "&f_E=2"
            case "Associate":
                jobExp = "&f_E=3"
            case "Mid-Senior level":
                jobExp = "&f_E=4"
            case "Director":
                jobExp = "&f_E=5"
            case "Executive":
                jobExp = "&f_E=6"
        for index in range (1,len(jobtExpArray)):
            match jobtExpArray[index]:
                case "Internship":
                    jobExp += "%2C1"
                case "Entry level":
                    jobExp +="%2C2"
                case "Associate":
                    jobExp +="%2C3"
                case "Mid-Senior level":
                    jobExp += "%2C4"
                case "Director":
                    jobExp += "%2C5"
                case "Executive":
                    jobExp  +="%2C6"

        return jobExp

    def datePosted(self):
        datePosted = ""
        match config.datePosted[0]:
            case "Any Time":
                datePosted = ""
            case "Past Month":
                datePosted = "&f_TPR=r2592000&"
            case "Past Week":
                datePosted = "&f_TPR=r604800&"
            case "Past 24 hours":
                datePosted = "&f_TPR=r86400&"
        return datePosted

    def jobType(self):
        jobTypeArray = config.jobType
        firstjobType = jobTypeArray[0]
        jobType = ""
        match firstjobType:
            case "Full-time":
                jobType = "&f_JT=F"
            case "Part-time":
                jobType = "&f_JT=P"
            case "Contract":
                jobType = "&f_JT=C"
            case "Temporary":
                jobType = "&f_JT=T"
            case "Volunteer":
                jobType = "&f_JT=V"
            case "Intership":
                jobType = "&f_JT=I"
            case "Other":
                jobType = "&f_JT=O"
        for index in range (1,len(jobTypeArray)):
            match jobTypeArray[index]:
                case "Full-time":
                    jobType += "%2CF"
                case "Part-time":
                    jobType +="%2CP"
                case "Contract":
                    jobType +="%2CC"
                case "Temporary":
                    jobType += "%2CT"
                case "Volunteer":
                    jobType += "%2CV"
                case "Intership":
                    jobType  +="%2CI"
                case "Other":
                    jobType  +="%2CO"
        jobType += "&"
        return jobType

    def remote(self):
        remoteArray = config.remote
        firstJobRemote = remoteArray[0]
        jobRemote = ""
        match firstJobRemote:
            case "On-site":
                jobRemote = "f_WT=1"
            case "Remote":
                jobRemote = "f_WT=2"
            case "Hybrid":
                jobRemote = "f_WT=3"
        for index in range (1,len(remoteArray)):
            match remoteArray[index]:
                case "On-site":
                    jobRemote += "%2C1"
                case "Remote":
                    jobRemote += "%2C2"
                case "Hybrid":
                    jobRemote += "%2C3"

        return jobRemote

    def salary(self):
        salary = ""
        match config.salary[0]:
            case "$40,000+":
                salary = "f_SB2=1&"
            case "$60,000+":
                salary = "f_SB2=2&"
            case "$80,000+":
                salary = "f_SB2=3&"
            case "$100,000+":
                salary = "f_SB2=4&"
            case "$120,000+":
                salary = "f_SB2=5&"
            case "$140,000+":
                salary = "f_SB2=6&"
            case "$160,000+":
                salary = "f_SB2=7&"    
            case "$180,000+":
                salary = "f_SB2=8&"    
            case "$200,000+":
                salary = "f_SB2=9&"                  
        return salary

    def sortBy(self):
        sortBy = ""
        match config.sort[0]:
            case "Recent":
                sortBy = "sortBy=DD"
            case "Relevent":
                sortBy = "sortBy=R"                
        return sortBy
