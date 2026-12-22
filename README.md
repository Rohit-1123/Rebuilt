# Rebuilt

Photograph a vehicle at pickup and return, mark the damage, and compare the two.

**Check every photo yourself.** Automatic detection finds crash damage but misses most dents, scratches and broken glass.

## Install

1. Download the newest `Rebuilt-Setup-<version>.exe` from [Releases](https://github.com/Rohit-1123/Rebuilt/releases).
2. Run it. If Windows SmartScreen warns you, choose **More info**, then **Run anyway**. The installer is not code-signed.
3. Open **Rebuilt** and choose **Create new account**.

Needs 64-bit Windows 10 or 11 with Microsoft Edge.

## Use

1. Add a vehicle and choose **Start pickup inspection**.
2. Add a photo of each side: front, back, left and right. Add close-ups, wheels or the interior if you want.
   To use your phone's camera, choose **Use my phone's camera** and scan the code. The phone must be on the same Wi-Fi.
3. Accept, correct or delete each finding, and add any damage that was missed.
   Fill in the handover details, choose **Complete inspection**, and let the customer sign.
4. When the vehicle comes back, choose **Start return for this pickup** and repeat.
5. Choose **Compare with pickup** to see what changed and add repair costs, or **Report** to make a PDF.

Take both sets of photos from similar angles, or the comparison may say "uncertain". In the report, draw boxes over
faces and number plates to blur them; the app does not find them for you.

## Your data

- Everything stays on your PC, in `%LOCALAPPDATA%\Rebuilt`. Accounts are not shared between computers.
  Once a day the app asks GitHub whether a newer version exists; it sends none of your data.
- To back up, open **More** and choose **Make a backup**, then copy the file somewhere else. It is not encrypted, and
  backups on the PC are removed after 14 days. To restore, use **Restore a Rebuilt backup** in the Start menu.
- Phone photos cross your Wi-Fi unencrypted. Only use a network you trust.
- Do not use Rebuilt on a PC shared with people you do not trust: they could read its data.
- Close the app before uninstalling. Uninstalling keeps your data.
- Keep the recovery code you get at sign-up. It is the only way back in if a sole owner forgets the password. If you
  have none, make one under **More**, **Account**.

Running from source, hosting or contributing: [DEVELOPMENT.md](DEVELOPMENT.md).
