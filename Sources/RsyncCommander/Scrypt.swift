// Len macOS (export obľúbených): PBKDF2 z CommonCrypto.
#if canImport(AppKit)
import CommonCrypto
import Foundation

/// scrypt (RFC 7914): odvodenie kľúča z hesla, ktoré potrebuje veľa pamäte. Skúšanie hesiel na grafických
/// kartách či špeciálnom hardvéri je tak oveľa drahšie než pri PBKDF2. Python ho má v `hashlib.scrypt`,
/// takže súbor zašifrovaný na Macu prečíta okno na Linuxe a Windowse a naopak.
enum Scrypt {
    static func derive(password: [UInt8], salt: [UInt8], n: Int, r: Int, p: Int, length: Int) -> [UInt8]? {
        guard n > 1, n & (n - 1) == 0, r > 0, p > 0, length > 0 else { return nil }
        let words = 32 * r  // jeden blok = 128·r bajtov
        guard var b = pbkdf2(password, salt, length: p * 128 * r) else { return nil }
        var x = [UInt32](repeating: 0, count: words)
        var y = [UInt32](repeating: 0, count: words)
        var v = [UInt32](repeating: 0, count: words * n)
        for chunk in 0..<p {
            let base = chunk * 128 * r
            for k in 0..<words {
                let o = base + 4 * k
                x[k] = UInt32(b[o]) | UInt32(b[o + 1]) << 8 | UInt32(b[o + 2]) << 16 | UInt32(b[o + 3]) << 24
            }
            x.withUnsafeMutableBufferPointer { xp in
                y.withUnsafeMutableBufferPointer { yp in
                    v.withUnsafeMutableBufferPointer { vp in
                        let X = xp.baseAddress!, Y = yp.baseAddress!, V = vp.baseAddress!
                        for i in 0..<n {
                            (V + i * words).update(from: X, count: words)
                            blockMix(X, Y, r)
                        }
                        for _ in 0..<n {
                            let j = Int(X[(2 * r - 1) * 16]) & (n - 1)
                            let row = V + j * words
                            for k in 0..<words { X[k] ^= row[k] }
                            blockMix(X, Y, r)
                        }
                    }
                }
            }
            for k in 0..<words {
                let o = base + 4 * k
                b[o] = UInt8(truncatingIfNeeded: x[k]); b[o + 1] = UInt8(truncatingIfNeeded: x[k] >> 8)
                b[o + 2] = UInt8(truncatingIfNeeded: x[k] >> 16); b[o + 3] = UInt8(truncatingIfNeeded: x[k] >> 24)
            }
        }
        return pbkdf2(password, b, length: length)
    }

    /// PBKDF2-HMAC-SHA256 s jedným kolom (časť scryptu).
    private static func pbkdf2(_ password: [UInt8], _ salt: [UInt8], length: Int) -> [UInt8]? {
        var out = [UInt8](repeating: 0, count: length)
        let status = password.withUnsafeBufferPointer { pass in
            pass.withMemoryRebound(to: CChar.self) { chars in
                CCKeyDerivationPBKDF(CCPBKDFAlgorithm(kCCPBKDF2), chars.baseAddress, password.count, salt, salt.count,
                                     CCPseudoRandomAlgorithm(kCCPRFHmacAlgSHA256), 1, &out, length)
            }
        }
        return status == kCCSuccess ? out : nil
    }

    /// BlockMix so Salsa20/8; `b` má 32·r slov, `y` je pomocné miesto rovnakej veľkosti.
    private static func blockMix(_ b: UnsafeMutablePointer<UInt32>, _ y: UnsafeMutablePointer<UInt32>, _ r: Int) {
        var t = [UInt32](repeating: 0, count: 16)
        t.withUnsafeMutableBufferPointer { tp in
            let T = tp.baseAddress!
            T.update(from: b + (2 * r - 1) * 16, count: 16)
            for i in 0..<(2 * r) {
                for k in 0..<16 { T[k] ^= b[i * 16 + k] }
                salsa(T)
                // Párne bloky do prvej polovice, nepárne do druhej.
                (y + ((i & 1) * r + (i >> 1)) * 16).update(from: T, count: 16)
            }
        }
        b.update(from: y, count: 32 * r)
    }

    @inline(__always) private static func rotl(_ a: UInt32, _ n: UInt32) -> UInt32 { (a << n) | (a >> (32 - n)) }

    private static func salsa(_ s: UnsafeMutablePointer<UInt32>) {
        var x0 = s[0], x1 = s[1], x2 = s[2], x3 = s[3], x4 = s[4], x5 = s[5], x6 = s[6], x7 = s[7]
        var x8 = s[8], x9 = s[9], x10 = s[10], x11 = s[11], x12 = s[12], x13 = s[13], x14 = s[14], x15 = s[15]
        for _ in 0..<4 {
            x4 ^= rotl(x0 &+ x12, 7); x8 ^= rotl(x4 &+ x0, 9); x12 ^= rotl(x8 &+ x4, 13); x0 ^= rotl(x12 &+ x8, 18)
            x9 ^= rotl(x5 &+ x1, 7); x13 ^= rotl(x9 &+ x5, 9); x1 ^= rotl(x13 &+ x9, 13); x5 ^= rotl(x1 &+ x13, 18)
            x14 ^= rotl(x10 &+ x6, 7); x2 ^= rotl(x14 &+ x10, 9); x6 ^= rotl(x2 &+ x14, 13); x10 ^= rotl(x6 &+ x2, 18)
            x3 ^= rotl(x15 &+ x11, 7); x7 ^= rotl(x3 &+ x15, 9); x11 ^= rotl(x7 &+ x3, 13); x15 ^= rotl(x11 &+ x7, 18)
            x1 ^= rotl(x0 &+ x3, 7); x2 ^= rotl(x1 &+ x0, 9); x3 ^= rotl(x2 &+ x1, 13); x0 ^= rotl(x3 &+ x2, 18)
            x6 ^= rotl(x5 &+ x4, 7); x7 ^= rotl(x6 &+ x5, 9); x4 ^= rotl(x7 &+ x6, 13); x5 ^= rotl(x4 &+ x7, 18)
            x11 ^= rotl(x10 &+ x9, 7); x8 ^= rotl(x11 &+ x10, 9); x9 ^= rotl(x8 &+ x11, 13); x10 ^= rotl(x9 &+ x8, 18)
            x12 ^= rotl(x15 &+ x14, 7); x13 ^= rotl(x12 &+ x15, 9); x14 ^= rotl(x13 &+ x12, 13); x15 ^= rotl(x14 &+ x13, 18)
        }
        s[0] &+= x0; s[1] &+= x1; s[2] &+= x2; s[3] &+= x3; s[4] &+= x4; s[5] &+= x5; s[6] &+= x6; s[7] &+= x7
        s[8] &+= x8; s[9] &+= x9; s[10] &+= x10; s[11] &+= x11; s[12] &+= x12; s[13] &+= x13; s[14] &+= x14; s[15] &+= x15
    }
}
#endif
