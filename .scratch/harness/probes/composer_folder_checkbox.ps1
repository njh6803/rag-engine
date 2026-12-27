# 새 세션 화면의 폴더 버튼 메뉴에서 `폴더` 하위 메뉴의 체크 상자가 어떻게 움직이는지 잰다. 아무것도 보내지 않는다.
# `tools/open_session.ps1` 의 함수를 AST 에서 이름으로 떼어 쓴다(스크립트 전체를 돌리면 동작이 실행된다).
#
#   pwsh -NoProfile -File .scratch/harness/probes/composer_folder_checkbox.ps1 -Step look
#       앱 창의 입력창(Edit) 값의 길이와 앞 40자, `환경:`·`모델:` 버튼의 이름을 읽기만 한다. -SaveTo 를 주면 값 전체를 그 폴더에 쓴다.
#   … -Step open       사이드바의 `새 세션` 버튼을 눌러 새 세션 화면을 연다(남은 초안이 있으면 그대로 보인다).
#   … -Step env        환경 버튼을 펼쳐 맨 위 단계의 메뉴 항목·라디오 버튼·체크 상자 이름을 읽고 접는다.
#   … -Step envpick -Path <환경 이름>  `환경` 하위 메뉴에서 그 이름의 라디오 버튼을 고른다(화면을 원래 상태로 되돌릴 때 썼다).
#   … -Step repair -Path <전체 경로>
#       남아 있는 초안 화면에 `send` 가 폴더를 확인하고 고치는 함수를 그대로 부른다(딥링크를 쏘지 않고 보내지 않는다).
#   … -Step diag -Path <전체 경로> [-Job] [-Restore <환경 이름>] [-Collapse]
#       폴더를 고른 뒤 0.3초마다 옛 버튼 요소와 새로 찾은 버튼의 펼침 상태, 하위 메뉴의 유무를 찍는다. -Job 이면 `Toggle` 을
#       스크립트처럼 시간 제한 잡(Invoke-PatternTimed) 안에서 부른다. -Restore 를 주면 잰 뒤 `환경` 하위 메뉴에서
#       그 이름의 라디오를 골라 화면을 되돌린다. -Collapse 면 `Toggle` 직후에 버튼이 아직 펼침으로 읽힐 때 접기를 부른다.
# `look` 밖의 단계는 `send` 와 같은 잠금을 잡고 돈다. 화면을 바꾸는 사이에 다른 열기가 새 세션 화면을 덮지 않게 한다.
# 폴더를 바꾸는 toggle·repair·diag 는 -Restore <환경 이름> 이 있어야 돈다. 끝나면 그 환경으로 되돌린다.
#   … -Step list       폴더 버튼 메뉴의 `폴더` 하위 메뉴 항목(도움말, 상태, 지원 패턴)을 읽고 접는다.
#   … -Step toggle -Path <전체 경로>
#       도움말이 그 경로인 항목 하나를 Toggle 하고, 메뉴가 남았는지, 켜진 항목이 어떻게 바뀌었는지 읽고 접는다.
param(
    [Parameter(Mandatory)] [ValidateSet('look', 'open', 'env', 'envpick', 'list', 'toggle', 'repair', 'diag')] [string] $Step,
    [string] $Path,
    [string] $SaveTo,
    [switch] $Job,
    [string] $Restore,
    [switch] $Collapse
)

$ErrorActionPreference = 'Stop'
if ($Step -in 'toggle', 'repair', 'diag' -and -not $Restore) { throw "$Step 는 폴더를 바꾼다. -Restore <지금 환경 이름> 을 준다." }
$script = Join-Path $PSScriptRoot '..\..\..\tools\open_session.ps1'
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $script), [ref]$null, [ref]$null)
foreach ($found in $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $false)) {
    . ([scriptblock]::Create($found.Extent.Text))
}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$Auto = [System.Windows.Automation.AutomationElement]
$Scope = [System.Windows.Automation.TreeScope]
$Types = [System.Windows.Automation.ControlType]
$TimeoutSec = 10
$script:HungCalls = 0

function Get-Descendants($root, $type) {
    $cond = New-Object System.Windows.Automation.PropertyCondition($Auto::ControlTypeProperty, $type)
    return @($root.FindAll($Scope::Descendants, $cond))
}

function Get-Boxes($win) {
    return @(Get-Descendants $win $Types::Edit | Where-Object { try { $_.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern); $true } catch { $false } })
}

# 새 세션 화면의 폴더 버튼은 이름이 `환경: <이름>` 이거나, 폴더를 바꾼 뒤에는 `폴더: <이름>` 이었다.
function Find-EnvButton($box) {
    # 입력창 묶음 안에서만 찾는다. 위로 올라가며 찾으면 다른 세션 패널의 버튼에 닿는다.
    $button = try { Find-ComposerFolderButton $box } catch { $null }
    return $button
}

# 입력창 값이 있고(초안) 환경 버튼이 있는 입력창이 새 세션 화면의 것이다.
# 둘 이상이면 다른 세션 패널의 입력창을 고를 수 있어 멈춘다.
function Find-DraftBox($win) {
    $found = @(Get-Boxes $win | Where-Object { (Get-EditValue $_).Trim().Length -gt 1 -and (Find-EnvButton $_) })
    if ($found.Count -gt 1) { throw "초안이 든 입력창이 $($found.Count)개다. 어느 것이 새 세션의 것인지 가를 수 없다." }
    if ($found.Count -eq 1) { return $found[0] }
    return $null
}

function Read-Items($menu) {
    foreach ($el in (Get-Descendants $menu $Types::CheckBox)) {
        $patterns = @($el.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName -replace 'PatternIdentifiers.Pattern', '' })
        $state = try { "$($el.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Current.ToggleState)" } catch { '?' }
        [pscustomobject]@{ Element = $el; Help = $el.Current.HelpText; Name = $el.Current.Name; State = $state; Enabled = $el.Current.IsEnabled; Patterns = $patterns -join ',' }
    }
}

function Open-FolderMenu($win, $box) {
    $button = Find-EnvButton $box
    "button=$($button.Current.Name) state=$(Get-ExpandState $button)" | Write-Host
    "expand-button=$(Invoke-PatternTimed $button 'expand')" | Write-Host
    $item = Wait-For { Find-FolderByName $win $Types::MenuItem '폴더' } "'폴더' 항목" 5
    "expand-folder=$(Invoke-PatternTimed $item 'expand')" | Write-Host
    $menu = Wait-For {
        $m = Find-FolderByName $win $Types::Menu '폴더'
        if ($m -and @(Read-Items $m | Where-Object { $_.Help }).Count -gt 0) { $m }
    } "'폴더' 하위 메뉴" 5
    return $menu
}

function Show-Items($menu, [string] $label) {
    foreach ($i in (Read-Items $menu)) { "$label item help=[$($i.Help)] name=[$($i.Name)] state=$($i.State) enabled=$($i.Enabled) patterns=$($i.Patterns)" }
}

function Show-MenuState($win, $box, [string] $label) {
    $button = Find-EnvButton $box
    $state = if ($button) { try { Get-ExpandState $button } catch { "읽지 못함" } } else { '버튼 없음' }
    $menu = try { Find-FolderByName $win $Types::Menu '폴더' } catch { $null }
    "$label button=[$(if ($button) { $button.Current.Name })] expand=$state folder-submenu=$([bool]$menu)"
}

function Close-Menu($win, $box) {
    $button = Find-EnvButton $box
    if ($button -and (Test-Expanded $button)) { "collapse=$(Invoke-PatternTimed $button 'collapse')" }
    Start-Sleep -Milliseconds 800
    Show-MenuState $win $box 'after-close'
}

# 환경 하위 메뉴의 라디오로 환경을 고른다. 폴더 메뉴의 체크 상자를 누른 뒤 화면을 원래 상태로 되돌리는 데 쓴다.
function Select-Environment($win, $box, [string] $name) {
    $button = Find-EnvButton $box
    "expand-button=$(Invoke-PatternTimed $button 'expand')"
    "expand-sub=$(Invoke-PatternTimed (Wait-For { Find-FolderByName $win $Types::MenuItem '환경' } "'환경' 항목" 5) 'expand')"
    Start-Sleep -Milliseconds 1000
    $radios = @(Get-Descendants $win $Types::RadioButton | Where-Object { try { $_.Current.Name.StartsWith("$name , ") } catch { $false } })
    "radios=$($radios.Count)"
    if ($radios.Count -ne 1) { Close-Menu $win $box; throw "환경 '$name' 라디오가 $($radios.Count)개다." }
    "select=$(Invoke-PatternTimed $radios[0] 'select')"
    Start-Sleep -Milliseconds 1500
    Close-Menu $win $box
}

# 화면을 바꾸는 단계들. 호출하는 쪽이 잠금을 잡는다. 여기서는 프로세스를 끝내지 않는다(잠금을 놓기 전에 끝나면 다음
# 열기가 버려진 잠금으로 읽는다).
function Invoke-Step {
    if ($Step -eq 'open') {
        $buttons = @(Get-Descendants $win $Types::Button | Where-Object { try { $_.Current.Name -cmatch '^(새 세션|New session)' } catch { $false } })
        foreach ($b in $buttons) { "candidate=[$($b.Current.Name)]" }
        if ($buttons.Count -lt 1) { throw '새 세션 버튼을 찾지 못했다.' }
        $buttons[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        Start-Sleep -Milliseconds 1500
        "invoked=[$($buttons[0].Current.Name)]"
        "draft-box=$([bool](Find-DraftBox $win))"
        return
    }
    $box = Find-DraftBox $win
    if (-not $box) { throw '새 세션 화면의 입력창(환경: 버튼이 있는 묶음)을 찾지 못했다.' }
    $before = Get-EditValue $box
    "draft-length=$($before.Length)"
    if ($Step -eq 'env') {
        $button = Find-EnvButton $box
        "expand-button=$(Invoke-PatternTimed $button 'expand')"
        Start-Sleep -Milliseconds 1000
        try {
            # -Path 로 하위 메뉴 이름(`환경`, `저장소`)을 주면 그것을 펼친 뒤 읽는다.
            if ($Path) {
                "expand-sub=$(Invoke-PatternTimed (Wait-For { Find-FolderByName $win $Types::MenuItem $Path } "'$Path' 항목" 5) 'expand')"
                Start-Sleep -Milliseconds 1000
            }
            foreach ($type in $Types::MenuItem, $Types::RadioButton, $Types::CheckBox) {
                foreach ($el in (Get-Descendants $win $type)) {
                    $n = try { $el.Current.Name } catch { '' }
                    "$($type.ProgrammaticName -replace 'ControlType.', '') [$n] help=[$(try { $el.Current.HelpText } catch { '' })]"
                }
            }
        } finally { Close-Menu $win $box }
        "draft-length-after=$((Get-EditValue $box).Length)"
        return
    }
    if ($Step -eq 'repair') {
        $needle = $before.Substring(0, [Math]::Min(24, $before.Length))
        try {
            $shown = @(Read-ShownFolders $win $box)
            "read=$($shown -join '|')"
            "mismatch=$(Get-FolderMismatch $shown $Path)"
            if (Get-FolderMismatch $shown $Path) {
                $fixed = Repair-ShownFolder $win $box $needle $Path
                "fixed=$($fixed.Shown -join '|')"
                "read-after=$(@(Read-ShownFolders $win $fixed.Box) -join '|')"
            }
            "button-after=$((Find-ComposerFolderButton (Find-PromptBox $win $needle)).Current.Name)"
            "draft-unchanged=$((Get-EditValue (Find-PromptBox $win $needle)) -ceq $before)"
        } finally {
            if ($Restore) {
                $again = Find-PromptBox $win $needle
                try { Close-Menu $win $again } finally { Select-Environment $win $again $Restore }
            }
        }
        return
    }
    if ($Step -eq 'envpick') {
        Select-Environment $win $box $Path
        "draft-length-after=$((Get-EditValue $box).Length)"
        return
    }
    if ($Step -eq 'diag') {
        $button = Find-ComposerFolderButton $box
        "expand=$(Invoke-PatternTimed $button 'expand')"
        $item = Wait-For { Find-FolderByName $win $Types::MenuItem '폴더' } "'폴더' 항목" 5
        "expand-folder=$(Invoke-PatternTimed $item 'expand')"
        $menu = Wait-For {
            $m = Find-FolderByName $win $Types::Menu '폴더'
            if ($m -and @(Read-FolderMenuItems $m | Where-Object { $_.Help }).Count -gt 0) { $m }
        } "'폴더' 하위 메뉴" 5
        $target = @(Read-FolderMenuItems $menu | Where-Object { $_.Help -ieq $Path })[0]
        if ($target.Checked) { Close-Menu $win $box; throw '이미 켜져 있다' }
        try {
            if ($Job) { "toggle=$(Invoke-PatternTimed $target.Element 'toggle')" }
            else { $target.Element.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle(); 'toggle=direct' }
            if ($Collapse) {
                $at = Get-ExpandState $button
                "state-before-collapse=$at"
                if ($at -eq 'Expanded') { "collapse-during-close=$(Invoke-PatternTimed $button 'collapse')" }
            }
            $watch = [System.Diagnostics.Stopwatch]::StartNew()
            for ($i = 0; $i -lt 8; $i++) {
                $old = try { Get-ExpandState $button } catch { '읽지 못함' }
                $oldName = try { $button.Current.Name } catch { '읽지 못함' }
                $fresh = Find-ComposerFolderButton $box
                $now = if ($fresh) { try { Get-ExpandState $fresh } catch { '읽지 못함' } } else { '버튼 없음' }
                $sub = try { [bool](Find-FolderByName $win $Types::Menu '폴더') } catch { '읽지 못함' }
                "t=$([Math]::Round($watch.Elapsed.TotalSeconds, 1)) old=$old old-name=[$oldName] fresh=$now fresh-name=[$(if ($fresh) { $fresh.Current.Name })] submenu=$sub"
                Start-Sleep -Milliseconds 300
            }
        } finally {
            try {
                $fresh = Find-ComposerFolderButton $box
                if ($fresh -and (Get-ExpandState $fresh) -eq 'Expanded') {
                    "collapse-fresh=$(Invoke-PatternTimed $fresh 'collapse')"
                    Start-Sleep -Milliseconds 800
                }
                "final=$(Get-ExpandState (Find-ComposerFolderButton $box))"
            } finally {
                if ($Restore) { Select-Environment $win $box $Restore }
            }
        }
        "draft-length-after=$((Get-EditValue $box).Length)"
        return
    }
    $menu = Open-FolderMenu $win $box
    try {
        Show-Items $menu 'before'
        if ($Step -eq 'toggle') {
            if (-not $Path) { throw 'toggle 에는 -Path 가 필요하다.' }
            $target = @(Read-Items $menu | Where-Object { $_.Help -ieq $Path })
            "targets=$($target.Count)"
            if ($target.Count -ne 1) { throw "도움말이 '$Path' 인 항목이 $($target.Count)개다." }
            $target[0].Element.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle()
            "toggled=[$Path]"
            Start-Sleep -Milliseconds 1500
            Show-MenuState $win $box 'after-toggle'
            $left = try { Find-FolderByName $win $Types::Menu '폴더' } catch { $null }
            if ($left) { Show-Items $left 'after-toggle' }
        }
    } finally {
        try { Close-Menu $win $box }
        finally { if ($Step -eq 'toggle') { Select-Environment $win (Find-DraftBox $win) $Restore } }
    }
    $again = Find-DraftBox $win
    "draft-length-after=$(if ($again) { (Get-EditValue $again).Length } else { '입력창 없음' })"
}

"step=$Step at=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
$win = Get-ClaudeWindow
"window=[$($win.Current.Name)]"

if ($Step -eq 'look') {
    $n = 0
    foreach ($box in (Get-Boxes $win)) {
        $value = Get-EditValue $box
        $head = if ($value) { $value.Substring(0, [Math]::Min(40, $value.Length)) -replace '[\r\n]+', ' / ' } else { '' }
        $env = try { (Find-ComposerButton $box '환경:').Current.Name } catch { '가를 수 없음' }
        $model = try { (Find-ComposerButton $box '모델:').Current.Name } catch { '가를 수 없음' }
        "edit#$n length=$($value.Length) head=[$head] env=[$env] model=[$model]"
        if ($SaveTo -and $value) { $value | Set-Content -LiteralPath (Join-Path $SaveTo "edit$n.txt") -Encoding utf8NoBOM }
        $n++
    }
    "edits=$n"
    # 첫 입력창(초안)에서 위로 올라가며 버튼 이름이 늘어나는 모양을 본다.
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    $node = (Get-Boxes $win)[0]
    $seen = 0
    for ($i = 1; $i -le 20 -and $node; $i++) {
        $node = $walker.GetParent($node)
        if (-not $node) { break }
        $buttons = @(Get-Descendants $node $Types::Button | ForEach-Object { try { $_.Current.Name } catch { '' } })
        if ($buttons.Count -ne $seen) { "up$i buttons=$($buttons.Count): $(($buttons | Select-Object -First 14 | ForEach-Object { if ($_.Length -gt 30) { $_.Substring(0, 30) } else { $_ } }) -join ' | ')" }
        $seen = $buttons.Count
        if ($buttons.Count -gt 30) { break }
    }
    foreach ($b in (Get-Descendants $win $Types::Button)) {
        $name = try { $b.Current.Name } catch { '' }
        if ($name -cmatch '^(환경:|폴더|저장소|브랜치)' -or $name -cmatch '(제거|삭제|워크트리|worktree)') { "button=[$name] enabled=$($b.Current.IsEnabled)" }
    }
} else {
    Invoke-SendLocked 'Global\agent-os-open-session' 60 { Invoke-Step }
}
if ($script:HungCalls -gt 0) { "hung=$script:HungCalls"; [Environment]::Exit(0) }
