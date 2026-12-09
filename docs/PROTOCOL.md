# Protocol notes: derived vs assumed

## How the reference was used
`661.PBP` = PSP Update 6.61 (PARAM.SFO: `DISC_ID=MSTKUPDATE`, `CATEGORY=MG`, `UPDATER_VER=6.61`). Its DATA.PSAR was decrypted with the open-source `pspdecrypt` (John-K) and produced 456 flash files. Strings were then extracted from them. Some format strings were resolved to their call sites by disassembling MIPS code with capstone (lui/addiu pairs). Nothing from the firmware is committed to this repo.

## DERIVED from the firmware (verbatim strings; `%s` is the NP environment, assumed `np`)
| Module | String / finding |
|---|---|
| store_browser_plugin.prx | `http://nsx-e.%s.dl.playstation.net/nsx/psp?sid=%s&t=%d&c=%s&l=%d`, `https://nsx-e.sec.%s.dl.playstation.net/nsx/sec/EPLVI04b?sid=..`, `https://nsx.sec.%s.dl.playstation.net/nsx/sec/Xz78TMQ1Uf31VCYr`, `http://%s.dl.playstation.net/cdn/%s/%s/g`, User-Agent `PSPHTTP/0.1 STORE/0.1`, query keys `&skuid= &prdid= &catid= &cntid=`, uses module `np_commerce2_store` |
| store_checkout_plugin.prx | `http://nsx-e.%s.dl.playstation.net/nsx/psp?e=%d&t=%d&c=%s&l=%d&sid=%s%s`, UA `PSPHTTP/0.1 CHECKOUT/0.1`, `http://legaldoc.dl.playstation.net/ps3-eula/psn/%s_%s_%s.html` |
| np_commerce2.prx (disassembled) | host = `"%s.%s.%s" % ("native", env, "ac.playstation.net")`, scheme `https`, port 443; path = `"/%s/%s%s.%s" % ("native", prefix, action, "action")`; prefixes `store/ reg/ cam/ upgrade/ pwd/`; headers `Content-Type: application/x-www-form-urlencoded`, a fixed `Authorization: Basic ...`, `X-MediaInformation: PSP/480x272`, `Accept-Language`, `Cookie`, `X-NativeBuildVersion`, UA `commerce2/1.0 (PSP (PlayStation Portable); 4.00)`; params `username= password= categoryId= startPosition= maxCountOfResults= productId= skuId= skuIds= queryValue= ...` |
| np_commerce2_store.prx | action names `crSess delSess getCat getProd srchProd getWal getDrm purPrev addCart remCart clearCart getCart getTranHist authenticate crGuestSess getProdList ...` (~90 total) |
| np_core.prx | `https://auth.%s.ac.playstation.net/nav/auth`, form keys `serviceid= loginid= password= consoleid= cookie= first=`, content type `application/x-i-5-ticket`, failure marker `NG; reason=` |
| npinstaller_plugin.prx | `https://commerce.%s.ac.playstation.net/{cap,cdp,kdp}.m`, `https://account.%s.ac.playstation.net/ecomm/ingame/{start,finish}DownloadDRM` |
| libupdown.prx | `.psp.update.playstation.org`, `/update/psp/list2`, region dirs `/us/ /jp/ /eu/ /oa/../om/`, UA `PSPUpdate-agent/1.0.0 libhttp/1.0.0`, `Range: bytes=0-1` |
| netconf_plugin.prx | `http://fj00.psp.update.playstation.org/networktest/trial.txt` |
| npsignup/npadmin | `nsx.sec.%s.dl.playstation.net/.../NSXVID-PN.PC.%04X-REGTOP.xml`, nsx-e URL |
| others | `marlindownloader: https://mds.%s.ac.playstation.net/%s`, `libdnas_core: pspgate1.dnas.playstation.org`, `np_matching2: stun.playstation.net`, `libgameupdate: dl.playstation.net/tpl/` |
| flash0:/data/cert/CA_LIST.cer | fixed root store (see TLS.md) |

## ASSUMED / NOT VERIFIED
- The `%s` env value is `np` (configurable via `PSP_NP_ENV`). This is public knowledge from PS3/PSP research; the registry value itself was not read.
- **All response body formats** are our own XML (`<result code=..>`), and so is the auth ticket format. The real formats (signed binary tickets, the NSX XML schema) cannot be recovered from strings. The native store browser will likely not render our XML without further reverse engineering of the parser in store_browser_plugin.prx.
- Update-list file name `psp-updatelist.txt` and its XML layout come from public community documentation, not from the firmware.
- How the update host prefix (`fus01`/`fjXX`) is chosen was not resolved. The DNS wildcard covers every prefix.
- DNAS, Marlin/video DRM, matching/STUN and PSN profile services are redirected by DNS but not implemented.
