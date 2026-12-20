// Generated from missing-table's frontend/design/colours.json. Do not edit: change that file and run `npm run colours:build`.
import SwiftUI
import UIKit

extension Color {
    static let mtBrand50 = Color(uiColor: mtColour(0xEEF3FB))
    static let mtBrand100 = Color(uiColor: mtColour(0xD4E0F5))
    static let mtBrand200 = Color(uiColor: mtColour(0xAAC3EA))
    static let mtBrand300 = Color(uiColor: mtColour(0x779EDB))
    static let mtBrand400 = Color(uiColor: mtColour(0x4A72C9))
    static let mtBrand500 = Color(uiColor: mtColour(0x1E40AF))
    static let mtBrand600 = Color(uiColor: mtColour(0x1A3793))
    static let mtBrand700 = Color(uiColor: mtColour(0x152C75))
    static let mtBrand800 = Color(uiColor: mtColour(0x112357))
    static let mtBrand900 = Color(uiColor: mtColour(0x0C1838))

    static let mtAccent50 = Color(uiColor: mtColour(0xFEF6E7))
    static let mtAccent100 = Color(uiColor: mtColour(0xFDE8BF))
    static let mtAccent200 = Color(uiColor: mtColour(0xFBD187))
    static let mtAccent300 = Color(uiColor: mtColour(0xF9B84E))
    static let mtAccent400 = Color(uiColor: mtColour(0xF59E0B))
    static let mtAccent500 = Color(uiColor: mtColour(0xD97F06))
    static let mtAccent600 = Color(uiColor: mtColour(0xB45309))
    static let mtAccent700 = Color(uiColor: mtColour(0x8F3F0A))
    static let mtAccent800 = Color(uiColor: mtColour(0x6B2F0A))
    static let mtAccent900 = Color(uiColor: mtColour(0x45200A))

    /// The page.
    static let mtSurface = mtColour(light: 0xF8FAFC, dark: 0x0A0E1A)
    /// Striped rows and unselected chips. Must be visible on the page and on a card (SB-1008).
    static let mtSurfaceAlt = mtColour(light: 0xF1F5F9, dark: 0x1A2338)
    /// Cards, menus and form fields.
    static let mtCard = mtColour(light: 0xFFFFFF, dark: 0x131A2E)
    /// Text.
    static let mtFg = mtColour(light: 0x0F172A, dark: 0xE8EEF7)
    /// Quieter text.
    static let mtFgMuted = mtColour(light: 0x5F6F86, dark: 0x94A3B8)
    /// Borders and separators. Must be visible on a card (SB-1008).
    static let mtLine = mtColour(light: 0xE2E8F0, dark: 0x2A3A57)
    /// Good news, as text.
    static let mtSuccess = mtColour(light: 0x166534, dark: 0x4ADE80)
    /// Needs attention, as text.
    static let mtWarning = mtColour(light: 0x92400E, dark: 0xFBBF24)
    /// Errors, as text.
    static let mtDanger = mtColour(light: 0xB91C1C, dark: 0xF87171)
    /// A filled red button, behind white text.
    static let mtDangerSolid = mtColour(light: 0xB91C1C, dark: 0xB91C1C)
    /// The background of an error panel.
    static let mtDangerPanel = mtColour(light: 0xFEE2E2, dark: 0x4C1113)
    /// Text on an error panel.
    static let mtOnDangerPanel = mtColour(light: 0x7F1D1D, dark: 0xFECACA)
    /// Grass, behind white lines and text.
    static let mtPitch = mtColour(light: 0x226E3E, dark: 0x164A2C)
}

private func mtColour(_ rgb: UInt32) -> UIColor {
    UIColor(
        red: CGFloat((rgb >> 16) & 0xFF) / 255,
        green: CGFloat((rgb >> 8) & 0xFF) / 255,
        blue: CGFloat(rgb & 0xFF) / 255,
        alpha: 1
    )
}

/// Follows light and dark mode.
private func mtColour(light: UInt32, dark: UInt32) -> Color {
    Color(uiColor: UIColor { mtColour($0.userInterfaceStyle == .dark ? dark : light) })
}
