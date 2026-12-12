// ==WindhawkMod==
// @id              windows-navigation-bar-ru
// @name            Панель навигации Windows
// @description     Кнопки «Домой» и «Недавние» в стиле Android для Windows
// @version         1.1
// @author          ArthurVesta, Copilot
// @include         explorer.exe
// @compilerOptions -ldwmapi -lshell32 -lgdi32 -luser32 -lole32 -lcomctl32
// @license         MIT
// ==/WindhawkMod==

// ==WindhawkModReadme==
/*
# Панель навигации Windows

Добавляет на рабочий стол панель с двумя кнопками:
![Mouse Gestures](https://raw.githubusercontent.com/DragonHtmIL/ArthurVesta/main/images/20261212_102709.gif)
- **Домой** сворачивает все приложения и показывает рабочий стол.
- **Недавние** открывает переключатель приложений. Активное приложение всегда
  отображается первой карточкой. Нажмите карточку для активации или X для закрытия.
- Можно выбрать выравнивание кнопок, задать размеры кнопок и значков и включить автоскрытие.
- При автоскрытии панель плавно уезжает вниз; наведите указатель на нижний край,
  чтобы показать ее.
- В разделе недавних есть локализованная кнопка закрытия всех приложений,
  сообщение при пустом списке и закрытие приложения свайпом вверх.
- У панели скруглены верхние углы, у карточек приложений — все углы;
  миниатюры заполняют область предпросмотра с обрезкой по краям.
- Переключатель недавних приложений занимает всю рабочую область и перекрывает панель.
- Карточки приложений оставляют снизу свободное место высотой с панель навигации.

Переключатель показывает живые миниатюры DWM, если они доступны.
*/
// ==/WindhawkModReadme==

// ==WindhawkModSettings==
/*
- alignment: 1
  $name: Выравнивание кнопок
  $description: Положение кнопок навигации по горизонтали.
  $options:
  - 0: Слева
  - 1: По центру
  - 2: Справа
- buttonWidth: 112
  $name: Ширина кнопки
  $description: Ширина каждой кнопки навигации в пикселях.
- buttonHeight: 64
  $name: Высота кнопки
  $description: Высота каждой кнопки навигации в пикселях.
- iconSize: 24
  $name: Размер значков
  $description: Размер значков панели навигации и приложений в пикселях.
- autoHide: false
  $name: Автоматически скрывать панель
  $description: Скрывать панель при уходе указателя; наведите его на нижний край, чтобы показать.
- hideDelay: 600
  $name: Задержка автоскрытия
  $description: Задержка в миллисекундах перед скрытием панели после ухода указателя.
- accentRed: 0
  $name: Красный компонент акцента
- accentGreen: 120
  $name: Зеленый компонент акцента
- accentBlue: 212
  $name: Синий компонент акцента
- opacity: 245
  $name: Прозрачность окон
  $description: Прозрачность панели и переключателя приложений (0-255).
*/
// ==/WindhawkModSettings==

#include <windows.h>
#include <windowsx.h>
#include <dwmapi.h>
#include <shellapi.h>
#include <commctrl.h>
#include <uxtheme.h>
#include <strsafe.h>

#include <algorithm>
#include <cstdlib>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

#ifndef NAVBAR_HOME_TEXT
#define NAVBAR_HOME_TEXT L"Домой"
#endif
#ifndef NAVBAR_RECENT_TEXT
#define NAVBAR_RECENT_TEXT L"Недавние"
#endif
#ifndef NAVBAR_TEXT_FLAGS
#define NAVBAR_TEXT_FLAGS 0
#endif

namespace {

constexpr wchar_t kBarClassName[] = L"WindhawkWindowsNavigationBar";
constexpr wchar_t kOverlayClassName[] = L"WindhawkWindowsNavigationOverlay";
constexpr wchar_t kCardClassName[] = L"WindhawkWindowsNavigationCard";
constexpr UINT kRefreshTimerId = 1;
constexpr UINT kRefreshIntervalMs = 500;
constexpr UINT kAutoHideTimerId = 2;
constexpr UINT kAutoHideCheckIntervalMs = 100;
constexpr UINT kBarAnimationTimerId = 3;
constexpr UINT kBarAnimationIntervalMs = 15;
constexpr UINT kBarAnimationDurationMs = 180;
constexpr int kRevealEdgeHeight = 4;
constexpr int kWindowCornerRadius = 16;
constexpr UINT kSettingsChangedMessage = WM_APP + 1;

struct Settings {
    int alignment = 1;
    int buttonWidth = 112;
    int buttonHeight = 64;
    int iconSize = 24;
    bool autoHide = false;
    int hideDelay = 600;
    BYTE accentRed = 0;
    BYTE accentGreen = 120;
    BYTE accentBlue = 212;
    BYTE opacity = 245;
};

struct Card {
    HWND hwnd = nullptr;
    HWND app = nullptr;
    HTHUMBNAIL thumbnail = nullptr;
    std::wstring title;
    HICON icon = nullptr;
    bool hovered = false;
    bool closeHovered = false;
    bool focused = false;
    POINT pointerDown = {};
    bool pointerDownActive = false;
    bool swipeClosing = false;
};

enum class OverlayText {
    Title,
    NoApps,
    CloseAll,
};

Settings g_settings;
HWND g_barWindow = nullptr;
HWND g_overlayWindow = nullptr;
ATOM g_barClass = 0;
ATOM g_overlayClass = 0;
ATOM g_cardClass = 0;
bool g_overlayVisible = false;
bool g_barHomeHovered = false;
bool g_barRecentHovered = false;
bool g_closeAllHovered = false;
bool g_barTargetShown = true;
bool g_barAnimationActive = false;
int g_barAnimationStartY = 0;
int g_barAnimationTargetY = 0;
DWORD g_barAnimationStartTick = 0;
DWORD g_pointerLeaveTick = 0;
bool g_pointerLeavePending = false;
HANDLE g_uiThread = nullptr;
DWORD g_uiThreadId = 0;
HANDLE g_uiReadyEvent = nullptr;
bool g_uiReady = false;
std::vector<Card> g_cards;

void ApplySettings();

const wchar_t* GetOverlayText(OverlayText text) {
    switch (PRIMARYLANGID(GetUserDefaultUILanguage())) {
        case LANG_RUSSIAN:
            switch (text) {
                case OverlayText::Title:
                    return L"Недавние приложения";
                case OverlayText::NoApps:
                    return L"Нет недавно использованных приложений";
                case OverlayText::CloseAll:
                    return L"Закрыть все";
            }
            break;
        case LANG_HEBREW:
            switch (text) {
                case OverlayText::Title:
                    return L"אפליקציות אחרונות";
                case OverlayText::NoApps:
                    return L"אין אפליקציות שהיו בשימוש לאחרונה";
                case OverlayText::CloseAll:
                    return L"סגור הכל";
            }
            break;
    }

    switch (text) {
        case OverlayText::Title:
            return L"Recent apps";
        case OverlayText::NoApps:
            return L"No recently used apps";
        case OverlayText::CloseAll:
            return L"Close all";
    }
    return L"";
}

UINT GetOverlayTextFlags() {
    return PRIMARYLANGID(GetUserDefaultUILanguage()) == LANG_HEBREW
               ? DT_RTLREADING
               : 0;
}

void LoadSettings() {
    int alignment = Wh_GetIntSetting(L"alignment");
    int buttonWidth = Wh_GetIntSetting(L"buttonWidth");
    int buttonHeight = Wh_GetIntSetting(L"buttonHeight");
    int iconSize = Wh_GetIntSetting(L"iconSize");
    int autoHide = Wh_GetIntSetting(L"autoHide");
    int hideDelay = Wh_GetIntSetting(L"hideDelay");
    int opacity = Wh_GetIntSetting(L"opacity");
    int accentRed = Wh_GetIntSetting(L"accentRed");
    int accentGreen = Wh_GetIntSetting(L"accentGreen");
    int accentBlue = Wh_GetIntSetting(L"accentBlue");

    g_settings.alignment =
        alignment >= 0 && alignment <= 2 ? alignment : 1;
    g_settings.buttonWidth =
        std::max(80, std::min(buttonWidth > 0 ? buttonWidth : 112, 400));
    g_settings.buttonHeight =
        std::max(56, std::min(buttonHeight > 0 ? buttonHeight : 64, 240));
    g_settings.iconSize =
        std::max(8, std::min(iconSize > 0 ? iconSize : 24, 48));
    g_settings.autoHide = autoHide != 0;
    g_settings.hideDelay =
        std::max(100, std::min(hideDelay > 0 ? hideDelay : 600, 10000));
    g_settings.opacity = opacity > 0 ? static_cast<BYTE>(std::min(opacity, 255))
                                      : 245;
    g_settings.accentRed =
        accentRed >= 0 ? static_cast<BYTE>(std::min(accentRed, 255)) : 0;
    g_settings.accentGreen =
        accentGreen >= 0 ? static_cast<BYTE>(std::min(accentGreen, 255)) : 120;
    g_settings.accentBlue =
        accentBlue >= 0 ? static_cast<BYTE>(std::min(accentBlue, 255)) : 212;
}

COLORREF AccentColor() {
    return RGB(g_settings.accentRed, g_settings.accentGreen,
               g_settings.accentBlue);
}

UINT GetWindowDpi(HWND hwnd) {
    auto getDpiForWindow =
        reinterpret_cast<UINT(WINAPI*)(HWND)>(GetProcAddress(
            GetModuleHandle(L"user32.dll"), "GetDpiForWindow"));
    return getDpiForWindow ? getDpiForWindow(hwnd) : 96;
}

RECT GetDesktopWorkArea() {
    RECT rect = {};
    SystemParametersInfoW(SPI_GETWORKAREA, 0, &rect, 0);
    return rect;
}

int GetBarHeight(HWND hwnd) {
    int logicalHeight = g_settings.buttonHeight + 16;
    return MulDiv(logicalHeight, GetWindowDpi(hwnd), 96);
}

int GetBarWidth(HWND hwnd) {
    int logicalWidth = g_settings.buttonWidth * 2 + 24;
    return MulDiv(logicalWidth, GetWindowDpi(hwnd), 96);
}

int GetBarLeft(HWND hwnd, const RECT& workArea) {
    int width = GetBarWidth(hwnd);
    int margin = MulDiv(16, GetWindowDpi(hwnd), 96);
    if (g_settings.alignment == 0) {
        return workArea.left + margin;
    }
    if (g_settings.alignment == 2) {
        return workArea.right - width - margin;
    }
    return workArea.left + (workArea.right - workArea.left - width) / 2;
}

void ApplyRoundedRegion(HWND hwnd, bool roundTopOnly) {
    RECT rect = {};
    GetWindowRect(hwnd, &rect);
    int width = rect.right - rect.left;
    int height = rect.bottom - rect.top;
    if (width <= 0 || height <= 0) {
        return;
    }

    int radius = MulDiv(kWindowCornerRadius, GetWindowDpi(hwnd), 96);
    radius = std::max(1, std::min(radius, std::min(width, height) / 2));
    HRGN region = CreateRoundRectRgn(0, 0, width + 1, height + 1,
                                     radius * 2, radius * 2);
    if (!region) {
        Wh_Log(L"Failed to create rounded window region");
        return;
    }

    if (roundTopOnly) {
        HRGN lowerRect = CreateRectRgn(0, radius, width + 1, height + 1);
        if (!lowerRect) {
            DeleteObject(region);
            Wh_Log(L"Failed to create lower bar region");
            return;
        }
        int combineResult = CombineRgn(region, region, lowerRect, RGN_OR);
        DeleteObject(lowerRect);
        if (combineResult == ERROR) {
            DeleteObject(region);
            Wh_Log(L"Failed to combine rounded bar region");
            return;
        }
    }

    if (!SetWindowRgn(hwnd, region, TRUE)) {
        DWORD error = GetLastError();
        DeleteObject(region);
        Wh_Log(L"SetWindowRgn failed: %u", error);
    }
}

int GetBarTop(HWND hwnd, const RECT& workArea, bool shown) {
    int offset = shown
                     ? GetBarHeight(hwnd)
                     : MulDiv(kRevealEdgeHeight, GetWindowDpi(hwnd), 96);
    return workArea.bottom - offset;
}

void PositionBar(bool show) {
    if (!g_barWindow) {
        return;
    }

    RECT workArea = GetDesktopWorkArea();
    KillTimer(g_barWindow, kBarAnimationTimerId);
    g_barAnimationActive = false;
    g_barTargetShown = show;
    SetWindowPos(g_barWindow, HWND_TOPMOST,
                 GetBarLeft(g_barWindow, workArea),
                 GetBarTop(g_barWindow, workArea, show),
                 GetBarWidth(g_barWindow), GetBarHeight(g_barWindow),
                 SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

void AnimateBar(bool show) {
    if (!g_barWindow) {
        return;
    }

    if (!g_settings.autoHide && !g_overlayVisible) {
        PositionBar(true);
        return;
    }

    if (g_barTargetShown == show && !g_barAnimationActive) {
        return;
    }

    RECT workArea = GetDesktopWorkArea();
    RECT barRect = {};
    int currentY;
    if (IsWindowVisible(g_barWindow) &&
        GetWindowRect(g_barWindow, &barRect)) {
        currentY = barRect.top;
    } else {
        currentY = GetBarTop(g_barWindow, workArea, false);
    }

    g_barTargetShown = show;
    g_barAnimationStartY = currentY;
    g_barAnimationTargetY = GetBarTop(g_barWindow, workArea, show);
    g_barAnimationStartTick = GetTickCount();
    g_barAnimationActive =
        g_barAnimationStartY != g_barAnimationTargetY;

    SetWindowPos(g_barWindow, HWND_TOPMOST,
                 GetBarLeft(g_barWindow, workArea), currentY,
                 GetBarWidth(g_barWindow), GetBarHeight(g_barWindow),
                 SWP_NOACTIVATE | SWP_SHOWWINDOW);

    if (g_barAnimationActive) {
        SetTimer(g_barWindow, kBarAnimationTimerId,
                 kBarAnimationIntervalMs, nullptr);
    } else {
        KillTimer(g_barWindow, kBarAnimationTimerId);
    }
}

void UpdateBarAnimation() {
    if (!g_barAnimationActive || !g_barWindow) {
        KillTimer(g_barWindow, kBarAnimationTimerId);
        return;
    }

    DWORD elapsed = GetTickCount() - g_barAnimationStartTick;
    double progress =
        std::min(1.0, static_cast<double>(elapsed) /
                          kBarAnimationDurationMs);
    double easedProgress = 1.0 - (1.0 - progress) * (1.0 - progress);
    int y = g_barAnimationStartY + static_cast<int>(
                                        (g_barAnimationTargetY -
                                         g_barAnimationStartY) *
                                        easedProgress);

    RECT workArea = GetDesktopWorkArea();
    SetWindowPos(g_barWindow, HWND_TOPMOST,
                 GetBarLeft(g_barWindow, workArea), y,
                 GetBarWidth(g_barWindow), GetBarHeight(g_barWindow),
                 SWP_NOACTIVATE | SWP_SHOWWINDOW);

    if (progress >= 1.0) {
        g_barAnimationActive = false;
        KillTimer(g_barWindow, kBarAnimationTimerId);
    }
}

void UpdateAutoHide() {
    if (!g_barWindow) {
        return;
    }

    if (g_overlayVisible) {
        if (IsWindowVisible(g_barWindow)) {
            ShowWindow(g_barWindow, SW_HIDE);
        }
        KillTimer(g_barWindow, kBarAnimationTimerId);
        g_barAnimationActive = false;
        g_barTargetShown = false;
        g_pointerLeavePending = false;
        return;
    }

    if (!g_settings.autoHide) {
        AnimateBar(true);
        g_pointerLeavePending = false;
        return;
    }

    POINT cursor = {};
    if (!GetCursorPos(&cursor)) {
        return;
    }

    RECT workArea = GetDesktopWorkArea();
    int revealHeight =
        MulDiv(kRevealEdgeHeight, GetWindowDpi(g_barWindow), 96);
    bool inRevealEdge = cursor.x >= workArea.left &&
                        cursor.x < workArea.right &&
                        cursor.y >= workArea.bottom - revealHeight &&
                        cursor.y <= workArea.bottom;

    RECT barRect = {};
    bool overBar = GetWindowRect(g_barWindow, &barRect) &&
                   PtInRect(&barRect, cursor);

    if (inRevealEdge || overBar) {
        if (!g_barTargetShown || g_barAnimationActive) {
            AnimateBar(true);
        }
        g_pointerLeavePending = false;
        return;
    }

    if (!g_barTargetShown && !g_barAnimationActive) {
        g_pointerLeavePending = false;
        return;
    }

    DWORD now = GetTickCount();
    if (!g_pointerLeavePending) {
        g_pointerLeaveTick = now;
        g_pointerLeavePending = true;
    } else if (now - g_pointerLeaveTick >=
               static_cast<DWORD>(g_settings.hideDelay)) {
        AnimateBar(false);
        g_pointerLeavePending = false;
    }
}

std::wstring GetWindowTitle(HWND hwnd) {
    int length = GetWindowTextLengthW(hwnd);
    if (length <= 0) {
        return L"";
    }

    std::wstring title(static_cast<size_t>(length + 1), L'\0');
    int copied = GetWindowTextW(hwnd, title.data(), length + 1);
    title.resize(copied > 0 ? copied : 0);
    return title;
}

HICON GetWindowIcon(HWND hwnd) {
    HICON icon = nullptr;
    DWORD_PTR iconResult = 0;
    LRESULT result = SendMessageTimeoutW(
        hwnd, WM_GETICON, ICON_SMALL2, 0, SMTO_ABORTIFHUNG, 100,
        &iconResult);
    icon = reinterpret_cast<HICON>(iconResult);
    if (result != 0 && icon) {
        return icon;
    }

    icon = reinterpret_cast<HICON>(GetClassLongPtrW(hwnd, GCLP_HICONSM));
    if (!icon) {
        icon = reinterpret_cast<HICON>(GetClassLongPtrW(hwnd, GCLP_HICON));
    }
    return icon;
}

bool IsAppWindow(HWND hwnd) {
    if (!hwnd || hwnd == g_barWindow || hwnd == g_overlayWindow ||
        !IsWindowVisible(hwnd)) {
        return false;
    }

    HWND root = GetAncestor(hwnd, GA_ROOT);
    if (root != hwnd || GetWindow(hwnd, GW_OWNER) != nullptr) {
        return false;
    }

    LONG style = GetWindowLongW(hwnd, GWL_STYLE);
    LONG exStyle = GetWindowLongW(hwnd, GWL_EXSTYLE);
    if ((style & WS_CHILD) || (exStyle & WS_EX_TOOLWINDOW)) {
        return false;
    }

    DWORD cloaked = FALSE;
    if (SUCCEEDED(DwmGetWindowAttribute(
            hwnd, DWMWA_CLOAKED, &cloaked, sizeof(cloaked))) &&
        cloaked != FALSE) {
        return false;
    }

    wchar_t className[128] = {};
    GetClassNameW(hwnd, className, static_cast<int>(std::size(className)));
    if (_wcsicmp(className, L"Progman") == 0 ||
        _wcsicmp(className, L"WorkerW") == 0 ||
        _wcsicmp(className, L"Shell_TrayWnd") == 0 ||
        _wcsicmp(className, L"Windows.UI.Core.CoreWindow") == 0) {
        return false;
    }

    return GetWindowTextLengthW(hwnd) > 0;
}

BOOL CALLBACK CollectWindowsProc(HWND hwnd, LPARAM lParam) {
    auto* windows = reinterpret_cast<std::vector<HWND>*>(lParam);
    if (IsAppWindow(hwnd)) {
        windows->push_back(hwnd);
    }
    return TRUE;
}

std::vector<HWND> GetRunningWindows() {
    std::vector<HWND> windows;
    EnumWindows(CollectWindowsProc, reinterpret_cast<LPARAM>(&windows));

    HWND foreground = GetAncestor(GetForegroundWindow(), GA_ROOT);
    auto foregroundIt = std::find(windows.begin(), windows.end(), foreground);
    if (foregroundIt != windows.end() && foregroundIt != windows.begin()) {
        std::rotate(windows.begin(), foregroundIt, foregroundIt + 1);
    }
    return windows;
}

void CloseAllApps() {
    std::vector<HWND> windows = GetRunningWindows();
    for (HWND hwnd : windows) {
        PostMessageW(hwnd, WM_CLOSE, 0, 0);
    }
}

Card* FindCard(HWND app) {
    for (Card& card : g_cards) {
        if (card.app == app) {
            return &card;
        }
    }
    return nullptr;
}

RECT GetCloseButtonRect(const RECT& rect) {
    constexpr int margin = 8;
    constexpr int size = 32;
    return {rect.right - size - margin, rect.top + margin,
            rect.right - margin, rect.top + margin + size};
}

RECT GetThumbnailRect(const RECT& rect) {
    constexpr int topMargin = 52;
    return {rect.left + 1, rect.top + topMargin,
            rect.right - 1, rect.bottom - 1};
}

void UpdateThumbnail(Card& card) {
    if (!card.hwnd || !card.app) {
        return;
    }

    if (!card.thumbnail) {
        DwmRegisterThumbnail(card.hwnd, card.app, &card.thumbnail);
    }
    if (!card.thumbnail) {
        return;
    }

    RECT clientRect = {};
    GetClientRect(card.hwnd, &clientRect);
    RECT destination = GetThumbnailRect(clientRect);
    int destinationWidth = destination.right - destination.left;
    int destinationHeight = destination.bottom - destination.top;

    SIZE sourceSize = {};
    if (FAILED(DwmQueryThumbnailSourceSize(card.thumbnail, &sourceSize)) ||
        sourceSize.cx <= 0 || sourceSize.cy <= 0 ||
        destinationWidth <= 0 || destinationHeight <= 0) {
        DWM_THUMBNAIL_PROPERTIES properties = {};
        properties.dwFlags = DWM_TNP_VISIBLE;
        properties.fVisible = FALSE;
        DwmUpdateThumbnailProperties(card.thumbnail, &properties);
        return;
    }

    RECT source = {0, 0, sourceSize.cx, sourceSize.cy};
    int sourceWidthForDestination =
        MulDiv(sourceSize.cy, destinationWidth, destinationHeight);
    if (sourceWidthForDestination < sourceSize.cx) {
        int cropWidth = sourceWidthForDestination;
        source.left = (sourceSize.cx - cropWidth) / 2;
        source.right = source.left + cropWidth;
    } else {
        int cropHeight =
            MulDiv(sourceSize.cx, destinationHeight, destinationWidth);
        source.top = (sourceSize.cy - cropHeight) / 2;
        source.bottom = source.top + cropHeight;
    }

    DWM_THUMBNAIL_PROPERTIES properties = {};
    properties.dwFlags =
        DWM_TNP_RECTDESTINATION | DWM_TNP_RECTSOURCE | DWM_TNP_VISIBLE |
        DWM_TNP_OPACITY | DWM_TNP_SOURCECLIENTAREAONLY;
    properties.rcDestination = destination;
    properties.rcSource = source;
    properties.opacity = 255;
    properties.fVisible = TRUE;
    properties.fSourceClientAreaOnly = TRUE;
    DwmUpdateThumbnailProperties(card.thumbnail, &properties);
}

void DestroyCard(Card& card) {
    if (card.thumbnail) {
        DwmUnregisterThumbnail(card.thumbnail);
        card.thumbnail = nullptr;
    }
    if (card.hwnd) {
        DestroyWindow(card.hwnd);
        card.hwnd = nullptr;
    }
}

void ClearCards() {
    for (Card& card : g_cards) {
        DestroyCard(card);
    }
    g_cards.clear();
}

void LayoutCards() {
    if (!g_overlayWindow || g_cards.empty()) {
        return;
    }

    RECT overlayRect = {};
    GetClientRect(g_overlayWindow, &overlayRect);
    POINT overlayOrigin = {0, 0};
    if (!ClientToScreen(g_overlayWindow, &overlayOrigin)) {
        return;
    }
    int dpi = GetWindowDpi(g_overlayWindow);
    int horizontalMargin = MulDiv(24, dpi, 96);
    int topMargin = MulDiv(76, dpi, 96);
    int bottomMargin = GetBarHeight(g_barWindow);
    int gap = MulDiv(16, dpi, 96);

    int availableWidth =
        overlayRect.right - overlayRect.left - horizontalMargin * 2;
    int availableHeight =
        overlayRect.bottom - overlayRect.top - topMargin - bottomMargin;
    if (availableWidth <= 0 || availableHeight <= 0) {
        return;
    }

    if (g_cards.size() == 1) {
        SetWindowPos(g_cards[0].hwnd, HWND_TOPMOST,
                     overlayOrigin.x + horizontalMargin,
                     overlayOrigin.y + topMargin, availableWidth,
                     availableHeight, SWP_NOACTIVATE);
        UpdateThumbnail(g_cards[0]);
        return;
    }

    int firstWidth = availableWidth * 46 / 100;
    int remainingWidth = availableWidth - firstWidth - gap;
    int remainingCount = static_cast<int>(g_cards.size() - 1);
    int columns = std::min(3, remainingCount);
    int rows = (remainingCount + columns - 1) / columns;
    int cardWidth =
        (remainingWidth - gap * (columns - 1)) / columns;
    int cardHeight =
        (availableHeight - gap * (rows - 1)) / rows;
    SetWindowPos(g_cards[0].hwnd, HWND_TOPMOST,
                 overlayOrigin.x + horizontalMargin,
                 overlayOrigin.y + topMargin, firstWidth, availableHeight,
                 SWP_NOACTIVATE);
    UpdateThumbnail(g_cards[0]);

    for (size_t i = 1; i < g_cards.size(); ++i) {
        int index = static_cast<int>(i - 1);
        int column = index % columns;
        int row = index / columns;
        int cardX = overlayOrigin.x + horizontalMargin + firstWidth + gap +
                    column * (cardWidth + gap);
        int cardY = overlayOrigin.y + topMargin +
                    row * (cardHeight + gap);
        SetWindowPos(g_cards[i].hwnd, HWND_TOPMOST, cardX, cardY, cardWidth,
                     cardHeight, SWP_NOACTIVATE);
        UpdateThumbnail(g_cards[i]);
    }
}

LRESULT CALLBACK CardWndProc(HWND hwnd, UINT message, WPARAM wParam,
                             LPARAM lParam) {
    Card* card = nullptr;
    for (Card& candidate : g_cards) {
        if (candidate.hwnd == hwnd) {
            card = &candidate;
            break;
        }
    }

    switch (message) {
        case WM_ERASEBKGND:
            return TRUE;

        case WM_PAINT: {
            PAINTSTRUCT paint = {};
            HDC dc = BeginPaint(hwnd, &paint);
            RECT rect = {};
            GetClientRect(hwnd, &rect);

            HBRUSH background =
                CreateSolidBrush(card && card->hovered ? RGB(52, 58, 66)
                                                       : RGB(31, 35, 41));
            FillRect(dc, &rect, background);
            DeleteObject(background);

            HBRUSH border = CreateSolidBrush(
                card && card->swipeClosing
                    ? RGB(220, 55, 62)
                    : card && card->focused ? AccentColor()
                                            : RGB(92, 99, 108));
            RECT borderRect = rect;
            FrameRect(dc, &borderRect, border);
            if (card && card->focused) {
                borderRect.left += 2;
                borderRect.top += 2;
                borderRect.right -= 2;
                borderRect.bottom -= 2;
                FrameRect(dc, &borderRect, border);
            }
            DeleteObject(border);

            int iconSize = MulDiv(g_settings.iconSize, GetWindowDpi(hwnd), 96);
            if (card && card->icon) {
                DrawIconEx(dc, 12, 10, card->icon, iconSize, iconSize, 0,
                           nullptr, DI_NORMAL);
            }

            SetBkMode(dc, TRANSPARENT);
            SetTextColor(dc, RGB(245, 247, 250));
            HFONT font = CreateFontW(
                22, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
                DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                L"Segoe UI");
            HGDIOBJ oldFont = SelectObject(dc, font);
            RECT titleRect = {20 + iconSize, 8, rect.right - 48, 44};
            DrawTextW(dc, card ? card->title.c_str() : L"", -1, &titleRect,
                      DT_SINGLELINE | DT_VCENTER | DT_END_ELLIPSIS);

            RECT closeRect = GetCloseButtonRect(rect);
            HBRUSH closeBrush = CreateSolidBrush(
                card && card->closeHovered ? RGB(196, 43, 51)
                                           : RGB(69, 75, 84));
            FillRect(dc, &closeRect, closeBrush);
            DeleteObject(closeBrush);

            HPEN pen = CreatePen(PS_SOLID, 2,
                                 card && card->closeHovered
                                     ? RGB(255, 255, 255)
                                     : RGB(220, 224, 230));
            HGDIOBJ oldPen = SelectObject(dc, pen);
            MoveToEx(dc, closeRect.left + 10, closeRect.top + 9, nullptr);
            LineTo(dc, closeRect.right - 10, closeRect.bottom - 9);
            MoveToEx(dc, closeRect.right - 10, closeRect.top + 9, nullptr);
            LineTo(dc, closeRect.left + 10, closeRect.bottom - 9);
            SelectObject(dc, oldPen);
            DeleteObject(pen);

            SelectObject(dc, oldFont);
            DeleteObject(font);
            EndPaint(hwnd, &paint);
            return 0;
        }

        case WM_MOUSEACTIVATE:
            return MA_NOACTIVATE;

        case WM_MOUSEMOVE: {
            if (!card) {
                break;
            }
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            RECT rect = {};
            GetClientRect(hwnd, &rect);
            RECT closeRect = GetCloseButtonRect(rect);
            bool closeHovered = PtInRect(&closeRect, point);
            if (!card->hovered || card->closeHovered != closeHovered) {
                card->hovered = true;
                card->closeHovered = closeHovered;
                InvalidateRect(hwnd, nullptr, TRUE);
            }
            if (card->pointerDownActive && (wParam & MK_LBUTTON)) {
                int deltaX = point.x - card->pointerDown.x;
                int deltaY = point.y - card->pointerDown.y;
                int swipeThreshold =
                    MulDiv(60, GetWindowDpi(hwnd), 96);
                if (deltaY <= -swipeThreshold &&
                    std::abs(deltaY) > std::abs(deltaX) &&
                    !card->swipeClosing) {
                    card->swipeClosing = true;
                    InvalidateRect(hwnd, nullptr, TRUE);
                }
            }

            TRACKMOUSEEVENT track = {};
            track.cbSize = sizeof(track);
            track.dwFlags = TME_LEAVE;
            track.hwndTrack = hwnd;
            TrackMouseEvent(&track);
            return 0;
        }

        case WM_MOUSELEAVE:
            if (card) {
                card->hovered = false;
                card->closeHovered = false;
                InvalidateRect(hwnd, nullptr, TRUE);
            }
            return 0;

        case WM_LBUTTONDOWN: {
            if (!card || !card->app) {
                break;
            }
            card->pointerDown = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            card->pointerDownActive = true;
            card->swipeClosing = false;
            SetCapture(hwnd);
            return 0;
        }

        case WM_LBUTTONUP: {
            if (!card || !card->app) {
                break;
            }
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            bool swipeClosing = card->swipeClosing;
            card->pointerDownActive = false;
            card->swipeClosing = false;
            if (GetCapture() == hwnd) {
                ReleaseCapture();
            }

            RECT rect = {};
            GetClientRect(hwnd, &rect);
            RECT closeRect = GetCloseButtonRect(rect);
            if (swipeClosing || PtInRect(&closeRect, point)) {
                PostMessageW(card->app, WM_CLOSE, 0, 0);
            } else if (PtInRect(&rect, point)) {
                DWORD processId = 0;
                GetWindowThreadProcessId(card->app, &processId);
                AllowSetForegroundWindow(processId);
                ShowWindow(card->app, IsIconic(card->app) ? SW_RESTORE
                                                           : SW_SHOW);
                SetForegroundWindow(card->app);
                BringWindowToTop(card->app);
                ShowWindow(g_overlayWindow, SW_HIDE);
                g_overlayVisible = false;
                ClearCards();
            }
            return 0;
        }

        case WM_CAPTURECHANGED:
            if (card) {
                card->pointerDownActive = false;
                card->swipeClosing = false;
            }
            return 0;

        case WM_SIZE:
            ApplyRoundedRegion(hwnd, false);
            if (card) {
                UpdateThumbnail(*card);
            }
            return 0;
    }

    return DefWindowProcW(hwnd, message, wParam, lParam);
}

void CreateCard(HWND app) {
    HWND hwnd = CreateWindowExW(
        WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST, kCardClassName,
        L"", WS_POPUP | WS_VISIBLE, 0, 0, 100, 100, g_overlayWindow, nullptr,
        GetModuleHandle(nullptr), nullptr);
    if (!hwnd) {
        Wh_Log(L"Failed to create app card");
        return;
    }

    Card card;
    card.hwnd = hwnd;
    card.app = app;
    card.title = GetWindowTitle(app);
    card.icon = GetWindowIcon(app);
    card.focused = app == GetAncestor(GetForegroundWindow(), GA_ROOT);
    g_cards.push_back(std::move(card));
    UpdateThumbnail(g_cards.back());
}

void RefreshCards() {
    if (!g_overlayVisible) {
        return;
    }

    std::vector<HWND> runningWindows = GetRunningWindows();
    for (auto it = g_cards.begin(); it != g_cards.end();) {
        if (std::find(runningWindows.begin(), runningWindows.end(), it->app) ==
            runningWindows.end()) {
            DestroyCard(*it);
            it = g_cards.erase(it);
        } else {
            ++it;
        }
    }

    for (HWND app : runningWindows) {
        Card* card = FindCard(app);
        if (!card) {
            CreateCard(app);
            card = FindCard(app);
        }
        if (card) {
            card->title = GetWindowTitle(app);
            card->icon = GetWindowIcon(app);
            card->focused = app == GetAncestor(GetForegroundWindow(), GA_ROOT);
            InvalidateRect(card->hwnd, nullptr, TRUE);
        }
    }

    for (size_t i = 0; i < runningWindows.size(); ++i) {
        auto it = std::find_if(
            g_cards.begin(), g_cards.end(),
            [app = runningWindows[i]](const Card& card) {
                return card.app == app;
            });
        if (it != g_cards.end() && it != g_cards.begin() + i) {
            Card card = std::move(*it);
            g_cards.erase(it);
            g_cards.insert(g_cards.begin() + i, std::move(card));
        }
    }

    LayoutCards();
    InvalidateRect(g_overlayWindow, nullptr, FALSE);
}

void ShowOverlay(bool visible) {
    if (visible == g_overlayVisible) {
        return;
    }

    g_overlayVisible = visible;
    if (visible) {
        RECT workArea = GetDesktopWorkArea();
        SetWindowPos(g_overlayWindow, HWND_TOPMOST, workArea.left,
                     workArea.top, workArea.right - workArea.left,
                     workArea.bottom - workArea.top,
                     SWP_NOACTIVATE | SWP_SHOWWINDOW);
        KillTimer(g_barWindow, kBarAnimationTimerId);
        g_barAnimationActive = false;
        g_barTargetShown = false;
        ShowWindow(g_barWindow, SW_HIDE);
        RefreshCards();
    } else {
        ShowWindow(g_overlayWindow, SW_HIDE);
        ClearCards();
        PositionBar(!g_settings.autoHide);
        UpdateAutoHide();
    }
}

void MinimizeAllApps() {
    std::vector<HWND> windows = GetRunningWindows();
    for (HWND hwnd : windows) {
        ShowWindow(hwnd, SW_MINIMIZE);
    }
    ShowOverlay(false);
}

RECT GetBarButtonRect(HWND hwnd, bool recent) {
    RECT rect = {};
    GetClientRect(hwnd, &rect);
    int dpi = GetWindowDpi(hwnd);
    int width = MulDiv(g_settings.buttonWidth, dpi, 96);
    int height = MulDiv(g_settings.buttonHeight, dpi, 96);
    int padding = MulDiv(8, dpi, 96);
    int gap = MulDiv(8, dpi, 96);
    int left = padding + (recent ? width + gap : 0);
    int top = (rect.bottom - height) / 2;
    return {left, top, left + width, top + height};
}

RECT GetCloseAllButtonRect(HWND hwnd) {
    RECT rect = {};
    GetClientRect(hwnd, &rect);
    int dpi = GetWindowDpi(hwnd);
    int width = MulDiv(152, dpi, 96);
    int height = MulDiv(40, dpi, 96);
    int margin = MulDiv(24, dpi, 96);
    int top = MulDiv(18, dpi, 96);
    return {rect.right - width - margin, top,
            rect.right - margin, top + height};
}

void DrawHomeIcon(HDC dc, const RECT& rect, COLORREF color, int size) {
    HPEN pen = CreatePen(PS_SOLID, 2, color);
    HGDIOBJ oldPen = SelectObject(dc, pen);
    int cx = (rect.left + rect.right) / 2;
    int cy = (rect.top + rect.bottom) / 2;
    int half = size / 2;
    int roofHeight = size * 13 / 28;
    int wallInset = size * 4 / 28;
    MoveToEx(dc, cx - half, cy, nullptr);
    LineTo(dc, cx, cy - roofHeight);
    LineTo(dc, cx + half, cy);
    MoveToEx(dc, cx - half + wallInset, cy - size / 14, nullptr);
    LineTo(dc, cx - half + wallInset, cy + size * 3 / 7);
    LineTo(dc, cx + half - wallInset, cy + size * 3 / 7);
    LineTo(dc, cx + half - wallInset, cy - size / 14);
    SelectObject(dc, oldPen);
    DeleteObject(pen);
}

void DrawRecentIcon(HDC dc, const RECT& rect, COLORREF color, int size) {
    HBRUSH brush = CreateSolidBrush(color);
    int cx = (rect.left + rect.right) / 2;
    int cy = (rect.top + rect.bottom) / 2;
    int spacing = size / 3;
    int dotHalf = std::max(1, size / 14);
    for (int row = -1; row <= 1; ++row) {
        for (int column = -1; column <= 1; ++column) {
            int dotX = cx + column * spacing;
            int dotY = cy + row * spacing;
            RECT square = {dotX - dotHalf, dotY - dotHalf,
                           dotX + dotHalf + 1, dotY + dotHalf + 1};
            FillRect(dc, &square, brush);
        }
    }
    DeleteObject(brush);
}

LRESULT CALLBACK BarWndProc(HWND hwnd, UINT message, WPARAM wParam,
                            LPARAM lParam) {
    switch (message) {
        case WM_ERASEBKGND:
            return TRUE;

        case WM_PAINT: {
            PAINTSTRUCT paint = {};
            HDC dc = BeginPaint(hwnd, &paint);
            RECT rect = {};
            GetClientRect(hwnd, &rect);
            HBRUSH background = CreateSolidBrush(RGB(24, 27, 32));
            FillRect(dc, &rect, background);
            DeleteObject(background);

            HPEN line = CreatePen(PS_SOLID, 1, RGB(64, 70, 78));
            HGDIOBJ oldPen = SelectObject(dc, line);
            MoveToEx(dc, rect.left, rect.top, nullptr);
            LineTo(dc, rect.right, rect.top);
            SelectObject(dc, oldPen);
            DeleteObject(line);

            RECT homeRect = GetBarButtonRect(hwnd, false);
            RECT recentRect = GetBarButtonRect(hwnd, true);
            if (g_barHomeHovered) {
                HBRUSH hover = CreateSolidBrush(RGB(50, 56, 64));
                FillRect(dc, &homeRect, hover);
                DeleteObject(hover);
            }
            if (g_barRecentHovered) {
                HBRUSH hover = CreateSolidBrush(RGB(50, 56, 64));
                FillRect(dc, &recentRect, hover);
                DeleteObject(hover);
            }

            COLORREF textColor = RGB(238, 241, 245);
            HFONT font = CreateFontW(
                17, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                L"Segoe UI");
            HGDIOBJ oldFont = SelectObject(dc, font);
            SetBkMode(dc, TRANSPARENT);
            SetTextColor(dc, textColor);
            RECT homeIconRect = homeRect;
            homeIconRect.top += 4;
            homeIconRect.bottom -= 26;
            RECT recentIconRect = recentRect;
            recentIconRect.top += 4;
            recentIconRect.bottom -= 26;
            int iconSize = MulDiv(g_settings.iconSize, GetWindowDpi(hwnd), 96);
            int iconLimit =
                std::max(1, std::min(
                                static_cast<int>(homeIconRect.bottom -
                                                 homeIconRect.top),
                                static_cast<int>(homeIconRect.right -
                                                 homeIconRect.left)));
            iconSize = std::min(iconSize, iconLimit);
            DrawHomeIcon(dc, homeIconRect, textColor, iconSize);
            DrawRecentIcon(dc, recentIconRect, textColor, iconSize);

            RECT homeText = homeRect;
            homeText.top = homeText.bottom - 26;
            DrawTextW(dc, NAVBAR_HOME_TEXT, -1, &homeText,
                      DT_CENTER | DT_SINGLELINE | DT_VCENTER |
                          DT_END_ELLIPSIS | NAVBAR_TEXT_FLAGS);
            RECT recentText = recentRect;
            recentText.top = recentText.bottom - 26;
            DrawTextW(dc, NAVBAR_RECENT_TEXT, -1, &recentText,
                      DT_CENTER | DT_SINGLELINE | DT_VCENTER |
                          DT_END_ELLIPSIS | NAVBAR_TEXT_FLAGS);
            SelectObject(dc, oldFont);
            DeleteObject(font);

            EndPaint(hwnd, &paint);
            return 0;
        }

        case WM_MOUSEACTIVATE:
            return MA_NOACTIVATE;

        case WM_MOUSEMOVE: {
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            RECT homeRect = GetBarButtonRect(hwnd, false);
            RECT recentRect = GetBarButtonRect(hwnd, true);
            bool homeHovered = PtInRect(&homeRect, point);
            bool recentHovered = PtInRect(&recentRect, point);
            if (homeHovered != g_barHomeHovered ||
                recentHovered != g_barRecentHovered) {
                g_barHomeHovered = homeHovered;
                g_barRecentHovered = recentHovered;
                InvalidateRect(hwnd, nullptr, TRUE);
            }

            TRACKMOUSEEVENT track = {};
            track.cbSize = sizeof(track);
            track.dwFlags = TME_LEAVE;
            track.hwndTrack = hwnd;
            TrackMouseEvent(&track);
            return 0;
        }

        case WM_MOUSELEAVE:
            g_barHomeHovered = false;
            g_barRecentHovered = false;
            InvalidateRect(hwnd, nullptr, TRUE);
            return 0;

        case WM_LBUTTONDOWN: {
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            RECT homeRect = GetBarButtonRect(hwnd, false);
            RECT recentRect = GetBarButtonRect(hwnd, true);
            if (PtInRect(&homeRect, point)) {
                MinimizeAllApps();
            } else if (PtInRect(&recentRect, point)) {
                ShowOverlay(!g_overlayVisible);
            }
            return 0;
        }

        case WM_TIMER:
            if (wParam == kRefreshTimerId) {
                RefreshCards();
            } else if (wParam == kAutoHideTimerId) {
                UpdateAutoHide();
            } else if (wParam == kBarAnimationTimerId) {
                UpdateBarAnimation();
            }
            return 0;

        case kSettingsChangedMessage:
            ApplySettings();
            return 0;

        case WM_SIZE:
            ApplyRoundedRegion(hwnd, true);
            return 0;
    }

    return DefWindowProcW(hwnd, message, wParam, lParam);
}

LRESULT CALLBACK OverlayWndProc(HWND hwnd, UINT message, WPARAM wParam,
                                LPARAM lParam) {
    switch (message) {
        case WM_ERASEBKGND:
            return TRUE;

        case WM_PAINT: {
            PAINTSTRUCT paint = {};
            HDC dc = BeginPaint(hwnd, &paint);
            RECT rect = {};
            GetClientRect(hwnd, &rect);
            HBRUSH background = CreateSolidBrush(RGB(15, 18, 22));
            FillRect(dc, &rect, background);
            DeleteObject(background);

            HFONT font = CreateFontW(
                26, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
                DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                L"Segoe UI");
            HGDIOBJ oldFont = SelectObject(dc, font);
            SetBkMode(dc, TRANSPARENT);
            SetTextColor(dc, RGB(237, 240, 244));
            RECT titleRect = {24, 20, rect.right - 24, 62};
            DrawTextW(dc, GetOverlayText(OverlayText::Title), -1, &titleRect,
                      DT_SINGLELINE | DT_VCENTER | GetOverlayTextFlags());

            RECT closeAllRect = GetCloseAllButtonRect(hwnd);
            HBRUSH closeAllBrush =
                CreateSolidBrush(g_closeAllHovered ? RGB(196, 43, 51)
                                                   : RGB(145, 39, 45));
            FillRect(dc, &closeAllRect, closeAllBrush);
            DeleteObject(closeAllBrush);
            HFONT buttonFont = CreateFontW(
                16, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
                DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                L"Segoe UI");
            HGDIOBJ oldButtonFont = SelectObject(dc, buttonFont);
            SetTextColor(dc, RGB(255, 255, 255));
            DrawTextW(dc, GetOverlayText(OverlayText::CloseAll), -1,
                      &closeAllRect,
                      DT_CENTER | DT_SINGLELINE | DT_VCENTER |
                          GetOverlayTextFlags());
            SelectObject(dc, oldButtonFont);
            DeleteObject(buttonFont);

            if (g_cards.empty()) {
                HFONT emptyFont = CreateFontW(
                    24, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                    DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                    CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                    L"Segoe UI");
                HGDIOBJ oldEmptyFont = SelectObject(dc, emptyFont);
                RECT emptyRect = {40, 76, rect.right - 40, rect.bottom - 40};
                SetTextColor(dc, RGB(177, 184, 194));
                DrawTextW(dc, GetOverlayText(OverlayText::NoApps), -1,
                          &emptyRect,
                          DT_CENTER | DT_VCENTER | DT_SINGLELINE |
                              DT_END_ELLIPSIS | GetOverlayTextFlags());
                SelectObject(dc, oldEmptyFont);
                DeleteObject(emptyFont);
            }
            SelectObject(dc, oldFont);
            DeleteObject(font);
            EndPaint(hwnd, &paint);
            return 0;
        }

        case WM_MOUSEACTIVATE:
            return MA_NOACTIVATE;

        case WM_LBUTTONDOWN:
        {
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            RECT closeAllRect = GetCloseAllButtonRect(hwnd);
            if (PtInRect(&closeAllRect, point)) {
                CloseAllApps();
            } else {
                ShowOverlay(false);
            }
            return 0;
        }

        case WM_MOUSEMOVE: {
            POINT point = {GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
            RECT closeAllRect = GetCloseAllButtonRect(hwnd);
            bool hovered = PtInRect(&closeAllRect, point);
            if (hovered != g_closeAllHovered) {
                g_closeAllHovered = hovered;
                InvalidateRect(hwnd, &closeAllRect, TRUE);
            }
            TRACKMOUSEEVENT track = {};
            track.cbSize = sizeof(track);
            track.dwFlags = TME_LEAVE;
            track.hwndTrack = hwnd;
            TrackMouseEvent(&track);
            return 0;
        }

        case WM_MOUSELEAVE:
            if (g_closeAllHovered) {
                g_closeAllHovered = false;
                InvalidateRect(hwnd, nullptr, TRUE);
            }
            return 0;

        case WM_KEYDOWN:
            if (wParam == VK_ESCAPE) {
                ShowOverlay(false);
            }
            return 0;

        case WM_SIZE:
            LayoutCards();
            return 0;
    }

    return DefWindowProcW(hwnd, message, wParam, lParam);
}

bool RegisterWindowClasses() {
    HINSTANCE instance = GetModuleHandle(nullptr);

    WNDCLASSEXW barClass = {};
    barClass.cbSize = sizeof(barClass);
    barClass.lpfnWndProc = BarWndProc;
    barClass.hInstance = instance;
    barClass.hCursor = LoadCursor(nullptr, IDC_ARROW);
    barClass.hbrBackground = nullptr;
    barClass.lpszClassName = kBarClassName;
    g_barClass = RegisterClassExW(&barClass);

    WNDCLASSEXW overlayClass = {};
    overlayClass.cbSize = sizeof(overlayClass);
    overlayClass.lpfnWndProc = OverlayWndProc;
    overlayClass.hInstance = instance;
    overlayClass.hCursor = LoadCursor(nullptr, IDC_ARROW);
    overlayClass.hbrBackground = nullptr;
    overlayClass.lpszClassName = kOverlayClassName;
    g_overlayClass = RegisterClassExW(&overlayClass);

    WNDCLASSEXW cardClass = {};
    cardClass.cbSize = sizeof(cardClass);
    cardClass.lpfnWndProc = CardWndProc;
    cardClass.hInstance = instance;
    cardClass.hCursor = LoadCursor(nullptr, IDC_ARROW);
    cardClass.hbrBackground = nullptr;
    cardClass.lpszClassName = kCardClassName;
    g_cardClass = RegisterClassExW(&cardClass);

    return g_barClass && g_overlayClass && g_cardClass;
}

bool CreateUi() {
    DWORD commonStyle = WS_POPUP;
    DWORD commonExStyle =
        WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE;

    g_overlayWindow = CreateWindowExW(
        commonExStyle, kOverlayClassName, L"", commonStyle, 0, 0, 100, 100,
        nullptr, nullptr, GetModuleHandle(nullptr), nullptr);
    g_barWindow = CreateWindowExW(
        commonExStyle, kBarClassName, L"", commonStyle, 0, 0, 100, 100,
        nullptr, nullptr, GetModuleHandle(nullptr), nullptr);
    if (!g_overlayWindow || !g_barWindow) {
        return false;
    }

    SetWindowLongPtrW(g_overlayWindow, GWL_EXSTYLE,
                      GetWindowLongPtrW(g_overlayWindow, GWL_EXSTYLE) |
                          WS_EX_LAYERED);
    SetWindowLongPtrW(g_barWindow, GWL_EXSTYLE,
                      GetWindowLongPtrW(g_barWindow, GWL_EXSTYLE) |
                          WS_EX_LAYERED);
    SetLayeredWindowAttributes(g_overlayWindow, 0, g_settings.opacity,
                               LWA_ALPHA);
    SetLayeredWindowAttributes(g_barWindow, 0, g_settings.opacity,
                               LWA_ALPHA);

    PositionBar(!g_settings.autoHide);
    return true;
}

void ApplySettings() {
    LoadSettings();
    if (g_overlayWindow) {
        SetLayeredWindowAttributes(g_overlayWindow, 0, g_settings.opacity,
                                   LWA_ALPHA);
    }
    if (g_barWindow) {
        SetLayeredWindowAttributes(g_barWindow, 0, g_settings.opacity,
                                   LWA_ALPHA);
        PositionBar(!g_settings.autoHide || g_overlayVisible ||
                    g_barTargetShown);
        InvalidateRect(g_barWindow, nullptr, TRUE);
        g_pointerLeavePending = false;
        UpdateAutoHide();
        if (g_overlayVisible) {
            ShowOverlay(false);
            ShowOverlay(true);
        }
    }
}

DWORD WINAPI UiThreadProc(LPVOID) {
    LoadSettings();
    if (!RegisterWindowClasses() || !CreateUi()) {
        Wh_Log(L"Failed to initialize Windows Navigation Bar");
        g_uiReady = false;
        SetEvent(g_uiReadyEvent);
        return 1;
    }

    SetTimer(g_barWindow, kRefreshTimerId, kRefreshIntervalMs, nullptr);
    SetTimer(g_barWindow, kAutoHideTimerId, kAutoHideCheckIntervalMs, nullptr);
    g_uiReady = true;
    SetEvent(g_uiReadyEvent);

    MSG message = {};
    while (GetMessageW(&message, nullptr, 0, 0) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }

    if (g_barWindow) {
        KillTimer(g_barWindow, kRefreshTimerId);
        KillTimer(g_barWindow, kAutoHideTimerId);
        KillTimer(g_barWindow, kBarAnimationTimerId);
    }
    ClearCards();
    if (g_overlayWindow) {
        DestroyWindow(g_overlayWindow);
        g_overlayWindow = nullptr;
    }
    if (g_barWindow) {
        DestroyWindow(g_barWindow);
        g_barWindow = nullptr;
    }
    if (g_cardClass) {
        UnregisterClassW(kCardClassName, GetModuleHandle(nullptr));
        g_cardClass = 0;
    }
    if (g_overlayClass) {
        UnregisterClassW(kOverlayClassName, GetModuleHandle(nullptr));
        g_overlayClass = 0;
    }
    if (g_barClass) {
        UnregisterClassW(kBarClassName, GetModuleHandle(nullptr));
        g_barClass = 0;
    }
    g_overlayVisible = false;
    g_uiReady = false;
    return 0;
}

}  // namespace

BOOL Wh_ModInit() {
    g_uiReadyEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!g_uiReadyEvent) {
        return FALSE;
    }

    g_uiThread = CreateThread(nullptr, 0, UiThreadProc, nullptr, 0,
                              &g_uiThreadId);
    if (!g_uiThread) {
        CloseHandle(g_uiReadyEvent);
        g_uiReadyEvent = nullptr;
        return FALSE;
    }

    WaitForSingleObject(g_uiReadyEvent, 5000);
    CloseHandle(g_uiReadyEvent);
    g_uiReadyEvent = nullptr;
    if (!g_uiReady) {
        WaitForSingleObject(g_uiThread, 5000);
        CloseHandle(g_uiThread);
        g_uiThread = nullptr;
        g_uiThreadId = 0;
        return FALSE;
    }

    return TRUE;
}

void Wh_ModUninit() {
    if (g_uiThreadId != 0) {
        PostThreadMessageW(g_uiThreadId, WM_QUIT, 0, 0);
    }
    if (g_uiThread) {
        WaitForSingleObject(g_uiThread, 5000);
        CloseHandle(g_uiThread);
        g_uiThread = nullptr;
        g_uiThreadId = 0;
    }
}

void Wh_ModSettingsChanged() {
    if (g_barWindow) {
        PostMessageW(g_barWindow, kSettingsChangedMessage, 0, 0);
    }
}