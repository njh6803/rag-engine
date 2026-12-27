"""tools/open_session.ps1 의 창 찾기와 폴더 읽기. 스크립트에서 함수만 떼어 pwsh 로 부른다.

딥링크를 쏘고 앱의 접근성 트리를 누르는 부분은 실제 앱에서 손으로 확인한다. 여기서는 그 안의
판정과 멈추는 차례를 잰다. 스크립트 전체를 돌리면 창을 찾고 딥링크를 쏘므로 파워셸 AST 에서 이름으로
고른 함수만 정의한다. 앱을 만지는 함수는 시험 본문이 같은 이름의 가짜로 바꾼다. pwsh 를 띄우는 데
1초 안팎이 들어 시험 하나가 사례 여럿을 한 번에 넘긴다. pwsh 가 없으면 건너뛰지 않고 실패한다.

agent-os 의 같은 이름 시험에서 이 저장소로 옮긴 고침(harness 티켓 open-session-window-title 과
open-session-kept-prompt-and-one-collapse)의 몫만 옮겨 다시 썼다. 스크립트의 나머지 함수(모델 줄,
잠금, 경로 검사)의 시험은 agent-os 에 있다.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "tools" / "open_session.ps1"

# 사례마다 본문을 한 번 돌고 답을 글 하나로 모아 JSON 배열로 낸다. 본문이 던지면 그 문구가 답이다.
# 출력은 ASCII 로 이스케이프한다. 윈도의 pwsh 는 파이프로 가는 출력을 콘솔 코드 페이지로 쓴다.
_RUNNER = r"""
$ErrorActionPreference = 'Stop'
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $env:OPEN_SESSION_SCRIPT, [ref]$null, [ref]$null)
foreach ($name in $env:OPEN_SESSION_FUNCTIONS -split ',') {
    $isTarget = {
        param($node)
        $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
            $node.Name -eq $name
    }.GetNewClosure()
    $found = $ast.Find($isTarget, $true)
    if ($null -eq $found) { throw "missing function: $name" }
    . ([scriptblock]::Create($found.Extent.Text))
}
@@SETUP@@
$cases = ConvertFrom-Json ([Console]::In.ReadToEnd()) -NoEnumerate
$answers = @(foreach ($given in $cases) {
    try { "$(& { @@BODY@@ })" } catch { "오류: $($_.Exception.Message)" }
})
ConvertTo-Json -InputObject $answers -Compress -EscapeHandling EscapeNonAscii
"""


def _run(
    functions: Sequence[str], body: str, cases: Sequence[dict[str, object]], setup: str = ""
) -> list[str]:
    completed = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            _RUNNER.replace("@@SETUP@@", setup).replace("@@BODY@@", body),
        ],
        input=json.dumps(list(cases)),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        env={
            **os.environ,
            "OPEN_SESSION_SCRIPT": str(SCRIPT),
            "OPEN_SESSION_FUNCTIONS": ",".join(functions),
        },
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    answers: list[str] = json.loads(completed.stdout)
    assert len(answers) == len(cases)
    return answers


def _function_text(name: str) -> str:
    source = SCRIPT.read_text(encoding="utf-8")
    start = source.index(f"\nfunction {name}")
    return source[start : source.index("\nfunction ", start + 1)]


# 뒤의 값은 Invoke-Row 의 잡이 판정을 쓰는 길이다. 잡은 함수를 못 봐서 본문 글로 스크립트 블록을
# 만든다.
_IS_CLAUDE_WINDOW = """
$fromBody = [scriptblock]::Create(${function:Test-ClaudeWindow}.ToString())
"$(Test-ClaudeWindow $given.name $given.process),$(& $fromBody $given.name $given.process)"
"""


def test_데스크톱_앱의_창만_제목과_프로세스로_알아본다() -> None:
    windows = [
        # 앱이 세션 제목을 붙이기 전의 제목
        ("Claude", "claude", True),
        # 앱 19.39161.7.0(2026-12-22)은 보고 있는 세션의 제목을 앞에 붙인다
        ("chore/open-session-window-title — Claude", "claude", True),
        ("없음(머리는 dev, 지우지 않는다) — Claude", "claude", True),
        ("", "claude", False),
        ("Claude Code", "claude", False),
        ("claude", "claude", False),
        # 하이픈은 앱이 쓰는 구분이 아니다
        ("메모 - Claude", "claude", False),
        # 브라우저 탭은 제목 뒤에 브라우저 이름이 붙는다
        ("메모 — Claude - Google Chrome", "chrome", False),
        # 제목이 같아도 다른 프로그램의 창은 아니다
        ("메모 — Claude", "notepad", False),
        # 프로세스를 읽지 못한 창
        ("Claude", None, False),
    ]

    answers = _run(
        ["Test-ClaudeWindow"],
        _IS_CLAUDE_WINDOW,
        [{"name": name, "process": process} for name, process, _ in windows],
    )

    assert answers == [f"{known},{known}" for _, _, known in windows]


def test_창을_찾는_두_자리가_같은_판정을_쓴다() -> None:
    assert "Test-ClaudeWindow $_.Current.Name" in _function_text("Get-ClaudeWindow")
    assert "${function:Test-ClaudeWindow}.ToString()" in _function_text("Invoke-Row")
    assert "-eq 'Claude'" not in _function_text("Invoke-Row")


_REPO = "C:\\project\\rag-engine"


def _item(path: str | None, *, checked: bool = True, unread: bool = False) -> dict[str, object]:
    return {"Help": path, "Checked": checked, "Unread": unread}


_CHECKED_THEN_MISMATCH = """
$shown = @(Select-CheckedFolderPaths @($given.items))
$stops = if (Get-FolderMismatch $shown $given.folder) { '멈춤' } else { '보냄' }
"$($shown -join '|') $stops"
"""


def test_켜진_항목의_전체_경로가_Folder_와_같을_때만_보낸다() -> None:
    cases: list[tuple[list[dict[str, object]], str]] = [
        ([_item(_REPO)], f"{_REPO} 보냄"),
        ([_item(_REPO), _item("C:\\project\\agent", checked=False)], f"{_REPO} 보냄"),
        ([_item(_REPO), _item("", checked=False)], f"{_REPO} 보냄"),
        ([_item(_REPO), _item(_REPO)], f"{_REPO} 보냄"),
        # 마지막 토막만 같은 다른 폴더
        ([_item("D:\\other\\rag-engine")], "D:\\other\\rag-engine 멈춤"),
        ([_item(f"{_REPO}\\rag-engine")], f"{_REPO}\\rag-engine 멈춤"),
        # 세션에 폴더를 더해 둘이 켜졌으면 하나가 같아도 멈춘다
        ([_item(_REPO), _item("C:\\project\\agent")], f"{_REPO}|C:\\project\\agent 멈춤"),
        # 켜졌는지 모르거나, 켜졌는데 경로로 알아볼 수 없는 항목이 섞이면 읽은 것만으로 보내지
        # 않는다
        ([_item(_REPO), _item(None, checked=False, unread=True)], " 멈춤"),
        ([_item(_REPO), _item("")], " 멈춤"),
        ([_item(_REPO), _item("\\\\srv\\share")], " 멈춤"),
        ([_item(_REPO), _item("C:\\a\nD:\\b")], " 멈춤"),
        ([_item(_REPO, checked=False)], " 멈춤"),
        ([], " 멈춤"),
    ]

    answers = _run(
        ["Select-CheckedFolderPaths", "Get-FolderMismatch"],
        _CHECKED_THEN_MISMATCH,
        [{"items": items, "folder": _REPO} for items, _ in cases],
    )

    assert answers == [answer for _, answer in cases]


_STATES_TO_PATHS = """
$items = @($given.states | ForEach-Object { New-FolderMenuItem $_.path $_.state })
@(Select-CheckedFolderPaths $items) -join '|'
"""


def test_체크_상자는_꺼졌다고_읽힌_때만_꺼진_것으로_친다() -> None:
    other = "C:\\project\\agent"
    cases = [("Off", _REPO), ("On", f"{_REPO}|{other}"), ("Indeterminate", ""), ("", "")]

    answers = _run(
        ["New-FolderMenuItem", "Select-CheckedFolderPaths"],
        _STATES_TO_PATHS,
        [
            {"states": [{"path": _REPO, "state": "On"}, {"path": other, "state": state}]}
            for state, _ in cases
        ],
    )

    assert answers == [answer for _, answer in cases]
    # 메뉴를 읽는 쪽이 이 변환을 쓴다
    assert "New-FolderMenuItem $_.Current.HelpText $state" in _function_text("Read-FolderMenuItems")


def test_입력창_묶음에서_경로를_읽었으면_메뉴를_열지_않는다() -> None:
    setup = """
function Read-ShownFolderTexts($box) { return @($given.texts) }
function Read-ShownFoldersFromMenu($win, $box) { return @('메뉴에서 읽음') }
"""

    answers = _run(
        ["Read-ShownFolders"],
        "@(Read-ShownFolders 'win' 'box') -join '|'",
        [{"texts": [_REPO]}, {"texts": []}],
        setup,
    )

    assert answers == [_REPO, "메뉴에서 읽음"]


# 앱을 만지는 함수의 가짜. 폴더 버튼(부모)과 폴더 하위 메뉴가 열렸는지를 흉내 낸다. `sub` 는 하위
# 메뉴 펼치기의 답이고, `stuck` 이면 접기를 불러도 닫히지 않고, `hangs` 면 접기가 제한 시간을
# 넘기고, `slow` 면 접은 뒤 상태를 그 횟수만큼 읽어야 닫힌다. `unread` 는 버튼의 상태를 읽지 못하는
# 횟수이고, `vanishes` 면 하위 메뉴가 읽힌 뒤 접기 없이 사라진다.
_FAKE_MENU = """
class FakeTypes { static [string] $MenuItem = 'item'; static [string] $Menu = 'menu' }
$Types = [FakeTypes]
function Start-Sleep { }
function Find-ComposerFolderButton($box) { if (-not $given.no_button) { 'button' } }
function Get-ExpandState($el) {
    if ($script:closing -gt 0 -and (--$script:closing) -eq 0) {
        $script:parentOpen = $script:menuOpen = $false
    }
    if ($script:appClosing -gt 0 -and (--$script:appClosing) -eq 0) {
        $script:parentOpen = $script:menuOpen = $false
    }
    if ($script:unread-- -gt 0) { throw '읽지 못했다' }
    if ($script:parentOpen) { 'Expanded' } else { 'Collapsed' }
}
function Read-FolderMenuItems($menu) {
    return @($given.items | ForEach-Object {
            $enabled = [pscustomobject]@{ IsEnabled = -not $_.Disabled }
            $element = [pscustomobject]@{ Path = $_.Help; Current = $enabled }
            [pscustomobject]@{
                Help = $_.Help; Checked = $_.Checked; Unread = $_.Unread; Element = $element
            }
        })
}
function Wait-For($probe, $what, $seconds) {
    $hit = & $probe
    if ($hit) { return $hit }
    throw "$what 없음"
}
function Find-FolderByName($win, $type, $name) {
    if ($type -eq 'item' -and $script:parentOpen) { return 'item' }
    if ($type -eq 'menu' -and $script:menuOpen) {
        if ($given.vanishes) { $script:menuOpen = $false }
        return 'menu'
    }
}
function Invoke-PatternTimed($el, $action) {
    if ($action -eq 'toggle') {
        # 실제 앱은 체크 상자를 누르면 메뉴를 스스로 닫는다. 닫히는 동안에는 버튼이 아직 펼침이다
        $script:toggled += $el.Path
        if (-not $given.keeps_open) { $script:appClosing = 2 }
        return 'ok'
    }
    if ($action -eq 'collapse') {
        $script:collapses++
        # 닫히는 중에 접기를 부르면 부모 메뉴가 다시 열려 남는다(하위 메뉴만 사라진다)
        if ($script:appClosing -gt 0) {
            $script:appClosing = 0
            $script:menuOpen = $false
            return 'ok'
        }
        if ($given.hangs) { $script:HungCalls++; return 'collapse-hung' }
        if ($given.slow) { $script:closing = [int]$given.slow; return 'ok' }
        if (-not $given.stuck) { $script:parentOpen = $script:menuOpen = $false }
        return 'ok'
    }
    if ($el -eq 'button') { $script:parentOpen = $true; return 'ok' }
    if ($given.sub -ne 'ok') { return $given.sub }
    $script:menuOpen = $true
    return 'ok'
}
"""

_READ_MENU_FUNCTIONS = [
    "Read-ShownFoldersFromMenu",
    "Use-FolderMenu",
    "Close-ButtonMenu",
    "Select-CheckedFolderPaths",
]

_READ_MENU = """
$script:parentOpen = $script:menuOpen = $false
$script:unread = [int]$given.unread
$script:HungCalls = $script:collapses = $script:closing = $script:appClosing = 0
$read = try { @(Read-ShownFoldersFromMenu 'win' 'box') -join '|' } catch { $_.Exception.Message }
"열림=$($script:parentOpen) $read"
"""


def test_폴더_메뉴는_읽은_뒤_접고_접히지_않으면_읽은_값을_내지_않는다() -> None:
    items = [_item(_REPO)]
    read, sub_failed, stuck, stuck_after_failure, no_button = _run(
        _READ_MENU_FUNCTIONS,
        _READ_MENU,
        [
            {"items": items, "sub": "ok"},
            {"items": items, "sub": "expand-hung"},
            {"items": items, "sub": "ok", "stuck": True},
            {"items": items, "sub": "expand-hung", "stuck": True},
            {"items": items, "sub": "ok", "no_button": True},
        ],
        _FAKE_MENU,
    )

    assert read == f"열림=False {_REPO}"
    # 던지는 길에서도 접는다
    assert sub_failed.startswith("열림=False ")
    assert "펼치지 못했다(expand-hung)" in sub_failed
    # 열린 메뉴가 남은 채 보내기의 Enter 가 돌면 폴더 항목을 켜고 끌 수 있다. 읽은 값이 있어도
    # 던진다
    assert _REPO not in stuck
    assert "사라지지 않았다" in stuck
    # 다른 오류가 먼저 났어도 메뉴가 남은 것을 앞세운다. 보내기가 그 문구를 보고 다시 펼치지 않는다
    assert "사라지지 않았다" in stuck_after_failure
    assert "expand-hung" in stuck_after_failure
    assert "버튼을 찾지 못했다" in no_button


def test_버튼의_상태를_읽지_못하면_메뉴가_접힌_것으로_치지_않는다() -> None:
    base: dict[str, object] = {"items": [_item(_REPO)], "sub": "ok", "vanishes": True}
    never_read, read_later = _run(
        _READ_MENU_FUNCTIONS,
        _READ_MENU,
        [{**base, "unread": 99}, {**base, "unread": 1}],
        _FAKE_MENU,
    )

    # 하위 메뉴만 사라지고 부모 메뉴는 열려 있다
    assert never_read.startswith("열림=True ")
    assert "사라지지 않았다" in never_read
    assert _REPO not in never_read
    # 다음 회차에 읽히면 그때 접고 읽은 값을 낸다
    assert read_later == f"열림=False {_REPO}"


def test_접기는_멈추거나_먹지_않아도_한_번만_부른다() -> None:
    base: dict[str, object] = {"items": [_item(_REPO)], "sub": "ok"}
    closed, slow, stuck, hung = _run(
        _READ_MENU_FUNCTIONS,
        _READ_MENU + '"접기=$($script:collapses)"',
        [base, {**base, "slow": 3}, {**base, "stuck": True}, {**base, "hangs": True}],
        _FAKE_MENU,
    )

    assert closed == f"열림=False {_REPO} 접기=1"
    # 늦게 닫히는 동안 또 부르지 않고, 닫히면 읽은 값을 낸다
    assert slow == f"열림=False {_REPO} 접기=1", f"늦게 닫히는 메뉴를 기다리지 않는다: {slow}"
    for read in (stuck, hung):
        assert "사라지지 않았다" in read
        assert read.endswith(" 접기=1"), f"접기를 부른 횟수가 다르다: {read}"


def test_켜진_폴더를_확실히_읽지_못하면_그_까닭을_던진다() -> None:
    answers = _run(
        _READ_MENU_FUNCTIONS,
        _READ_MENU,
        [
            {"items": [_item(_REPO), _item(None, checked=False, unread=True)], "sub": "ok"},
            {"items": [_item(_REPO, checked=False)], "sub": "ok"},
        ],
        _FAKE_MENU,
    )

    for answer in answers:
        assert answer.startswith("열림=False '폴더' 하위 메뉴에 켜진 항목이 없거나")


def test_지시문은_글_전체가_그대로일_때만_그대로라고_본다() -> None:
    prompt = "/implement 티켓\n\n브랜치: chore/a\n모델: Opus"
    needle = "/implement 티켓"
    cases = [
        (prompt, prompt, True),
        # 앱이 첫 `/` 를 전각으로 바꿔 넣은 글
        ("／" + prompt[1:], "／" + prompt[1:], True),
        (prompt, prompt.replace("chore/a", "chore/b"), False),
        # 입력창에 잘못 닿은 글자는 대개 끝에 붙는다
        (prompt, prompt + "o", False),
        (prompt, prompt.replace("Opus", "opus"), False),
        # 눈에 보이지 않는 글자
        (prompt, prompt + "\u200b", False),
        (prompt, "", False),
        # 읽지 못했거나, 견주기 전에 이미 다른 글이었다
        ("", "", False),
        ("다른 글", "다른 글", False),
    ]

    answers = _run(
        ["Normalize-Slash", "Test-Needle", "Test-PromptKept"],
        "Test-PromptKept $given.before $given.after $given.needle",
        [{"before": before, "after": after, "needle": needle} for before, after, _ in cases],
    )

    assert answers == [str(kept) for *_, kept in cases]


# `Send-Prompt` 가 부르는 것의 가짜. 딥링크를 쏘지 않고 창도 만지지 않는다. `folder` 는 메뉴에서
# 읽히는 폴더다. `changed` 는 입력창의 글이 바뀌는 때다(read: 폴더를 읽는 동안, repair: 폴더를
# 고치는 동안, model: 모델을 고르는 동안, gap: 폴더를 읽은 뒤의 견줌 바로 뒤). `unreadable_once` 면
# 폴더를 처음 읽을 때 던지고, `repair_fails` 면 폴더를 고치지 못한다.
_FAKE_APP = r"""
class FakeAuto { static [string] $ControlTypeProperty = 'type' }
class FakeTypes { static [string] $Text = 'text'; static [string] $Button = 'button' }
class FakeScope { static [string] $Descendants = 'all' }
$Auto = [FakeAuto]
$Types = [FakeTypes]
$Scope = [FakeScope]
$Folder = 'C:\project\rag-engine'
$PromptFile = 'prompt.md'
function New-Object { }
function Start-Process { }
function Start-Sleep { }
function Get-Content { return $given.prompt }
function Get-RepoRoots { }
function Test-RepoFolder { }
function Get-PromptRoot { }
function Resolve-PromptFile { return 'prompt.md' }
function Convert-StartLine($line, $root) { return $line }
function Read-ModelLine {
    if (-not $given.no_model) { [pscustomobject]@{ Model = 'Opus'; Effort = 'high' } }
}
function Get-AppQuitMarker { }
function Get-ClaudeWindow {
    [pscustomobject]@{} | Add-Member -PassThru -MemberType ScriptMethod -Name FindAll -Value { }
}
function Find-ByName { }
function Wait-For { return 'element' }
function Change-Prompt($when) { if ($given.changed -eq $when) { $script:text += ' 끼어든 글' } }
function Get-EditValue {
    $value = $script:text
    if (++$script:values -eq 2) { Change-Prompt 'gap' }
    return $value
}
function Read-ShownFolderTexts { }
function Read-ShownFolders {
    if (++$script:reads -eq 1) {
        Change-Prompt 'read'
        if ($given.unreadable_once) { throw '아직 그려지지 않았다' }
    }
    if ($given.folder) { $given.folder } else { $Folder }
}
function Repair-ShownFolder {
    Change-Prompt 'repair'
    if ($given.repair_fails) { throw '폴더 항목이 없다' }
    return [pscustomobject]@{ Box = 'element'; Shown = @($Folder) }
}
function Read-DraftDefaults { }
function Set-ComposerModel { $script:picked = $true; Change-Prompt 'model' }
function Find-EnabledSendButton { }
function Press-Element { $script:pressed = $true; return 'invoke' }
function Get-PendingRestoreLine { }
function Restore-DraftDefaults { }
"""

_SEND = """
$script:text = $given.prompt
$script:pressed = $script:picked = $false
$script:values = $script:reads = $script:HungCalls = 0
$said = try { @(Send-Prompt) -join ' ' } catch { $_.Exception.Message }
"보냄=$($script:pressed) 모델=$($script:picked) $said"
"""

_OTHER = "D:\\other\\rag-engine"


def _send(cases: Sequence[dict[str, object]]) -> list[str]:
    prompt = "티켓을 구현한다\n\n모델: Opus / high"
    return _run(
        ["Send-Prompt", "Normalize-Slash", "Test-Needle", "Test-PromptKept", "Get-FolderMismatch"],
        _SEND,
        [{"prompt": prompt, **case} for case in cases],
        _FAKE_APP,
    )


def test_보내기는_지시문이_그대로이고_폴더가_맞을_때_보낸다() -> None:
    plain, no_model, read_later, repaired, unrepaired = _send(
        [
            {},
            {"no_model": True},
            {"unreadable_once": True},
            {"folder": _OTHER},
            {"folder": _OTHER, "repair_fails": True},
        ]
    )

    assert plain.startswith("보냄=True 모델=True "), plain
    assert no_model.startswith("보냄=True 모델=False "), no_model
    assert read_later.startswith("보냄=True 모델=True "), read_later
    assert repaired.startswith("보냄=True 모델=True "), repaired
    assert f"folder-fixed={_OTHER} -> {_REPO}" in repaired
    assert unrepaired.startswith("보냄=False 모델=False "), unrepaired
    assert "폴더 항목이 없다" in unrepaired
    assert "지시문이 바뀌" not in unrepaired


def test_보내기는_메뉴를_만지는_동안_지시문이_바뀌면_보내지_않는다() -> None:
    cases: list[tuple[dict[str, object], str]] = [
        ({"changed": "read"}, "모델=False 폴더를 읽는 사이"),
        # 다시 읽는 회차가 바뀐 글을 새 기준으로 삼지 않는다
        ({"changed": "read", "unreadable_once": True}, "모델=False 폴더를 읽는 사이"),
        ({"changed": "repair", "folder": _OTHER}, "모델=False 폴더를 고치는 사이"),
        (
            {"changed": "repair", "folder": _OTHER, "no_model": True},
            "모델=False 폴더를 고치는 사이",
        ),
        # 폴더를 고치지 못해 멈출 때도 사람이 이어서 보내므로 글이 바뀐 것을 앞세운다
        (
            {"changed": "repair", "folder": _OTHER, "repair_fails": True},
            "모델=False 폴더를 고치는 사이",
        ),
        ({"changed": "model"}, "모델=True 모델을 고르는 사이"),
        # 견줌과 견줌 사이에 바뀐 글도 처음 읽은 글과 견주면 드러난다
        ({"changed": "gap"}, "모델=True 모델을 고르는 사이"),
    ]
    answers = _send([given for given, _ in cases])

    for (given, stopped), answer in zip(cases, answers, strict=True):
        assert answer.startswith(f"보냄=False {stopped}"), f"멈춤이 다르다: {given}: {answer}"
    # 폴더가 어떻게 됐는지도 함께 알린다
    fixed, unfixed = answers[2], answers[4]
    assert "앱의 마지막 폴더도 바뀌었다" in fixed
    assert "폴더 항목이 없다" in unfixed
    # 폴더 쪽 문구의 "맞춘 뒤 보낸다"가 마지막 안내로 남지 않는다
    for stopped in (fixed, unfixed):
        assert stopped.endswith("확인하기 전에는 보내지 않는다."), f"끝 안내가 다르다: {stopped}"


def test_보내기는_메뉴로_읽은_폴더를_견준_뒤에만_모델을_고른다() -> None:
    text = _function_text("Send-Prompt")

    assert (
        text.index("Read-ShownFolderTexts $box")
        < text.index("Read-ShownFolders $win $box")
        < text.index("Get-FolderMismatch $shown $Folder")
        < text.index("Set-ComposerModel")
    )
    # 메뉴가 닫히지 않았거나 멈춘 호출이 남았으면 그 위에서 메뉴를 다시 펼치지 않는다
    assert "-like '*사라지지 않았다*') { break }" in text
    assert "if ($script:HungCalls -gt 0) { break }" in text
    # 입력창이 바뀌어 멈출 때도 메뉴를 읽지 못한 까닭과 고르지 않은 모델을 함께 알린다
    changed = next(line for line in text.splitlines() if "폴더를 읽는 사이" in line)
    assert "$menuNote$pickNote" in changed


_SELECT = """
$script:parentOpen = $script:menuOpen = $false
$script:unread = $script:HungCalls = $script:collapses = 0
$script:closing = $script:appClosing = 0
$script:toggled = @()
$said = try { Select-ComposerFolder 'win' 'box' $given.folder; '골랐다' }
catch { $_.Exception.Message }
"열림=$($script:parentOpen) 누름=$($script:toggled -join '|') $said 접기=$($script:collapses)"
"""

_SELECT_FUNCTIONS = [
    "Select-ComposerFolder",
    "Use-FolderMenu",
    "Close-ButtonMenu",
    "Get-FolderMismatch",
]


def test_폴더를_고를_때_전체_경로가_같은_항목만_누른다() -> None:
    other = "C:\\project\\agent"
    same_leaf = "D:\\other\\rag-engine"
    mine = _item(_REPO, checked=False)
    cases: list[tuple[list[dict[str, object]], str]] = [
        ([_item(other), mine], f"열림=False 누름={_REPO} 골랐다"),
        ([_item(other), _item(same_leaf, checked=False), mine], f"누름={_REPO} 골랐다"),
        # 끝의 구분자와 대소문자는 같은 폴더다
        (
            [_item(other), _item(_REPO.upper() + "\\", checked=False)],
            f"누름={_REPO.upper()}\\ 골랐다",
        ),
        ([_item(other), _item(same_leaf, checked=False)], "누름= '폴더' 하위 메뉴에 경로가"),
        ([_item(other), mine, mine], "누름= '폴더' 하위 메뉴에"),
        # 이미 켜진 항목은 누르지 않는다
        ([_item(other), _item(_REPO)], "누름= "),
        ([_item(other), {**mine, "Unread": True}], "누름= "),
        ([_item(other), {**mine, "Disabled": True}], "누름= "),
    ]

    answers = _run(
        _SELECT_FUNCTIONS,
        _SELECT,
        [{"items": items, "folder": _REPO, "sub": "ok"} for items, _ in cases],
        _FAKE_MENU,
    )

    for (items, expected), answer in zip(cases, answers, strict=True):
        assert expected in answer, f"{items}: {answer}"
        assert answer.startswith("열림=False "), f"메뉴를 연 채로 남겼다: {answer}"
    for answer in answers[3:]:
        assert "골랐다" not in answer, answer


def test_폴더를_고른_뒤_앱이_메뉴를_닫는_중에는_접기를_부르지_않는다() -> None:
    base: dict[str, object] = {
        "items": [_item(_REPO, checked=False)],
        "folder": _REPO,
        "sub": "ok",
    }
    closes_itself, keeps_open = _run(
        _SELECT_FUNCTIONS,
        _SELECT,
        [base, {**base, "keeps_open": True}],
        _FAKE_MENU,
    )

    # 닫히는 중에 접으면 부모 메뉴가 다시 열려 남는다
    assert closes_itself == f"열림=False 누름={_REPO} 골랐다 접기=0"
    # 앱이 열어 두면 기다린 뒤 접는다
    assert keeps_open == f"열림=False 누름={_REPO} 골랐다 접기=1"


def test_폴더를_누른_뒤에_난_오류만_마지막_폴더가_바뀌었을_수_있다고_한다() -> None:
    base: dict[str, object] = {
        "items": [_item(_REPO, checked=False)],
        "folder": _REPO,
        "sub": "ok",
    }
    stuck, no_menu, already_on = _run(
        _SELECT_FUNCTIONS,
        _SELECT,
        [
            {**base, "keeps_open": True, "stuck": True},
            {**base, "items": [], "stuck": True},
            # 하위 메뉴까지 연 뒤 누르기 전에 멈춘다
            {**base, "items": [_item(_REPO)]},
        ],
        _FAKE_MENU,
    )

    assert "사라지지 않았다" in stuck
    assert "앱의 마지막 폴더는 이미 바뀌었을 수 있다" in stuck
    assert "앱의 마지막 폴더" not in no_menu, no_menu
    assert "이미 켜져 있다" in already_on
    assert "앱의 마지막 폴더" not in already_on, already_on


_REPAIR = """
$script:HungCalls = 0
$said = try {
    $fixed = Repair-ShownFolder 'win' 'box' 'needle' $given.folder
    "고쳤다 $($fixed.Shown -join '|')"
} catch { $_.Exception.Message }
"고른=$($script:selected) $said"
"""

_FAKE_REPAIR = """
function Start-Sleep { }
function Select-ComposerFolder($win, $box, $folder) { $script:selected = $folder }
function Find-PromptBox { if ($given.two_boxes) { throw '입력창이 2개다.' }; return 'box' }
function Read-ShownFoldersFromMenu {
    if ($given.fails) { throw '메뉴를 읽지 못했다' }
    return @($given.shown)
}
"""


def test_폴더를_고른_뒤_켜진_폴더가_그것_하나일_때만_고쳤다고_한다() -> None:
    other = "C:\\project\\agent"
    fixed, added, kept, unreadable, two_boxes = _run(
        ["Repair-ShownFolder", "Get-FolderMismatch"],
        _REPAIR,
        [
            {"folder": _REPO, "shown": [_REPO]},
            # 앱이 바꾸지 않고 더하면 둘이 켜진다
            {"folder": _REPO, "shown": [_REPO, other]},
            {"folder": _REPO, "shown": [other]},
            {"folder": _REPO, "shown": [], "fails": True},
            {"folder": _REPO, "shown": [_REPO], "two_boxes": True},
        ],
        _FAKE_REPAIR,
    )

    assert fixed == f"고른={_REPO} 고쳤다 {_REPO}"
    for stopped in (added, kept, unreadable, two_boxes):
        assert "고쳤다" not in stopped, stopped
        assert "앱의 마지막 폴더" in stopped
    assert other in added
    assert "메뉴를 읽지 못했다" in unreadable


def test_폴더_버튼은_환경이나_폴더로_시작하는_이름이다() -> None:
    names = [
        ("환경: agent", True),
        ("폴더: rag-engine", True),
        ("실행 위치: 로컬", False),
        ("브랜치: dev", False),
        ("모델: Opus 5.6 높음", False),
        ("폴더 열기", False),
        ("", False),
    ]

    answers = _run(
        ["Test-FolderButtonName"],
        "Test-FolderButtonName $given.name",
        [{"name": name} for name, _ in names],
    )

    assert answers == [str(known) for _, known in names]
    assert "Test-FolderButtonName" in _function_text("Find-ComposerFolderButton")


# `split` 은 실패한 뒤 메뉴를 접으려고 키(Esc)를 보내지 않는다. 메뉴가 없을 때 보낸 Esc 는 앞에 있는
# 세션에 들어가 도는 턴을 끊는다(2026-12-27 에 방금 연 세션이 중단됐다). 가짜 앱은 열린 메뉴의 층(0
# 없음, 1 행 메뉴, 2 하위 메뉴까지)을 센다. `row` 는 옵션 버튼이 있는지, `opens` 는 옵션 버튼과
# '다음에서 열기'를 누른 뒤의 층, `split_item` 은 '분할 보기'가 보이는지, `collapses` 는 접기가
# 듣는지, `readable` 은 버튼의 상태를 읽을 수 있는지, `focusable` 은 붙이지 못한 뒤 누를 세션 행이
# 있는지다. `pressed_at` 은 옵션 버튼을 누를 때마다의 층이다(0 이 아니면 열린 메뉴 위에서 눌렀다).
_SPLIT = """
class FakeTypes { static [string] $Button = 'Button'; static [string] $MenuItem = 'MenuItem' }
$Types = [FakeTypes]
$script:depth = 0
$script:searches = $script:collapsed = 0
$script:keys = @()
$script:pressed = @()
$Title = 'chore/a'
function Get-ClaudeWindow { 'win' }
function Start-Sleep { }
function Wait-For([scriptblock] $probe, [string] $what, [int] $Seconds) {
    if ($what -like '사이드바 행*') { $script:searches++ }
    $found = & $probe
    if ($found) { return $found }
    throw "찾지 못했다: $what"
}
function Find-ByName($win, [string[]] $names, $type) {
    if ($type -eq 'Button') { if ($given.row) { return 'row' } else { return $null } }
    if ($names -contains '다음에서 열기' -and $script:depth -ge 1) { return 'open-in' }
    $shown = $script:depth -ge 2 -and $given.split_item
    if ($names -contains '분할 보기' -and $shown) { return 'split' }
    return $null
}
function Press-Element($el, [string] $key) {
    if ($el -eq 'row') {
        $script:pressed += $script:depth
        $script:depth = $given.opens[0]
    } elseif ($el -eq 'open-in') { $script:depth = $given.opens[1] } else { $script:depth = 0 }
    'pressed'
}
function Get-ExpandState($el) {
    if (-not $given.readable) { throw '요소가 무효다' }
    if ($script:depth -gt 0) { 'Expanded' } else { 'Collapsed' }
}
function Invoke-PatternTimed($el, [string] $action) {
    $script:collapsed++
    if ($given.collapses) { $script:depth = 0 }
    'ok'
}
function Send-Key([string] $key) { $script:keys += $key }
function Find-RowByTitle {
    if ($given.focusable) { [pscustomobject]@{ Current = [pscustomobject]@{ Name = 'row' } } }
}
function Invoke-Row { 'invoke' }
$said = try { @(Split-Session) -join ' ' } catch { "error=$($_.Exception.Message)" }
[pscustomobject]@{
    said = $said; keys = $script:keys -join ','; left = "$script:depth"
    searches = "$script:searches"; pressed_at = $script:pressed -join ','
    collapses = "$script:collapsed"
} | ConvertTo-Json -Compress
"""

_SPLIT_FUNCTIONS = [
    "Find-RowMenuButton",
    "Close-ButtonMenu",
    "Close-RowMenu",
    "Split-Session",
]


def _split(*cases: dict[str, object]) -> list[dict[str, str]]:
    app: dict[str, object] = {
        "row": True,
        "opens": [1, 2],
        "split_item": False,
        "collapses": True,
        "readable": True,
        "focusable": False,
    }
    answers = _run(_SPLIT_FUNCTIONS, _SPLIT, [{**app, **case} for case in cases])
    return [json.loads(answer) for answer in answers]


def test_split_은_어느_단계에서_실패해도_메뉴를_접으려고_키를_보내지_않는다() -> None:
    cases: list[tuple[dict[str, object], str]] = [
        # 행을 못 찾아 메뉴를 연 적이 없다
        ({"row": False}, ""),
        ({"opens": [0, 0]}, "0,0,0"),
        # 하위 메뉴를 열다 사람이 닫았다
        ({"opens": [1, 0]}, "0,0,0"),
        ({"opens": [1, 1]}, "0,0,0"),
        ({"opens": [1, 2]}, "0,0,0"),
        ({"collapses": False}, "0"),
        ({"readable": False}, "0"),
    ]

    shown = _split(*[given for given, _ in cases])

    for (given, pressed_at), answer in zip(cases, shown, strict=True):
        assert answer["keys"] == "", f"실패한 뒤 키를 보냈다: {given}: {answer}"
        assert answer["pressed_at"] == pressed_at, f"누른 자리가 다르다: {given}: {answer}"
        assert answer["said"].startswith("error="), f"{given}: {answer}"


def test_split_은_펼쳐진_메뉴만_접고_세_번까지_다시_시도한다() -> None:
    cases: list[tuple[dict[str, object], str]] = [
        ({"row": False}, "0"),
        # 사람이 닫은 메뉴는 접지 않는다
        ({"opens": [1, 0]}, "0"),
        ({"opens": [1, 2]}, "3"),
    ]

    shown = _split(*[given for given, _ in cases])

    for (given, collapses), answer in zip(cases, shown, strict=True):
        assert (answer["left"], answer["searches"]) == ("0", "3"), f"{given}: {answer}"
        assert answer["collapses"] == collapses, f"접은 횟수가 다르다: {given}: {answer}"


def test_split_은_메뉴가_닫힌_것을_확인하지_못하면_그_위에서_다시_누르지_않는다() -> None:
    cases: list[tuple[dict[str, object], str]] = [
        ({"collapses": False}, "1"),
        ({"readable": False}, "0"),
    ]

    shown = _split(*[{"focusable": True, **given} for given, _ in cases])

    for (given, collapses), answer in zip(cases, shown, strict=True):
        assert answer["pressed_at"] == "0", f"열린 메뉴 위에서 눌렀다: {given}: {answer}"
        assert answer["collapses"] == collapses, f"{given}: {answer}"
        assert " via invoke " in answer["said"], f"행을 앞에 띄우지 않았다: {answer}"
        assert "연 메뉴가 닫힌 것을 확인하지 못했다" in answer["said"], answer["said"]


def test_split_은_분할_보기를_누르면_메뉴를_건드리지_않고_끝난다() -> None:
    (shown,) = _split({"split_item": True})

    assert " attempt=1 " in shown["said"], f"한 번에 붙이지 못했다: {shown}"
    assert (shown["keys"], shown["collapses"]) == ("", "0"), f"끝난 뒤 메뉴를 건드렸다: {shown}"


def test_앞에_있는_창으로_키를_보내는_자리는_시험이_가짜로_바꾸는_함수_하나다() -> None:
    calls = [
        line.strip()
        for line in SCRIPT.read_text(encoding="utf-8").splitlines()
        if "::SendWait(" in line or "::Send(" in line
    ]

    assert calls == [
        "function Send-Key([string] $key) { [System.Windows.Forms.SendKeys]::SendWait($key) }"
    ], f"Send-Key 밖에서 키를 보낸다: {calls}"
