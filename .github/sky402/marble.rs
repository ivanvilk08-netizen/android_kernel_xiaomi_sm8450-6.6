//! Marble OTA4 read-only compatibility probe. Never constructs encryption settings.
use anyhow::{Result, ensure};
use skyward_block::fstab::Entry;

fn direct(rows: &[Entry], fs: &str) -> Result<Entry> {
    ensure!(matches!(fs, "f2fs" | "ext4"), "M402: unknown raw userdata filesystem");
    let mut candidates = rows.iter().filter(|e| e.mount_point == "/data" && e.filesystem == fs &&
        e.extra("metadata_encryption").is_none() &&
        !e.extras.iter().any(|v| matches!(v.split('=').next(), Some("encryptable" | "forceencrypt" | "forcefdeorfbe"))));
    let entry = candidates.next().ok_or_else(||anyhow::anyhow!("M402: no direct /data entry for {fs}; check port fstab"))?;
    ensure!(candidates.all(|other| other.extra("fileencryption")==entry.extra("fileencryption") && other.device==entry.device),
        "M402: competing /data policies for {fs}");
    ensure!(entry.extra("fileencryption").is_some() || !crate::encryption::files(rows),
        "M402: refusing to drop file encryption");
    Ok(entry.clone())
}

#[cfg(target_os = "android")]
pub fn select(rows: Vec<Entry>) -> Result<Vec<Entry>> {
    use anyhow::Context;
    use skyward_block::{mount,fstab,devnum,probe};
    use std::path::Path;
    use std::fs;
    use crate::encryption::{whole,key_dir};
    let Some((selected,_)) = whole(&rows)? else {return Ok(rows)};
    let meta = Path::new("/metadata");
    let part = fstab::partition("metadata")?.context("M402: no metadata entry")?;
    ensure!(part.mount_point=="/metadata" && part.filesystem=="ext4", "M402: unexpected metadata layout");
    let node = fstab::device(&part)?;
    if !mount::is_mount_point(meta)? {
        fs::create_dir_all(meta)?;
        let options = ["ro","noload","nosuid","nodev","noexec"].map(String::from);
        mount::mount(Path::new(&node),meta,"ext4",&options).context("M402: read-only metadata mount failed")?;
    }
    ensure!(mount::points_of(devnum(&node)?)?.iter().any(|p|p==meta),"M402: wrong metadata mount source");
    let dir = key_dir(selected)?;
    ensure!(dir.starts_with(meta) && !dir.components().any(|c|c==std::path::Component::ParentDir),
        "M402: unexpected metadata key directory");
    if dir.join("version").try_exists().context("M402: cannot inspect metadata key version")? {
        return Ok(rows)
    }
    match fs::symlink_metadata(&dir) {
        Err(e) if e.kind()==std::io::ErrorKind::NotFound => (),
        Err(e) => return Err(e).context("M402: key directory inaccessible"),
        Ok(_) => anyhow::bail!("M402: metadata key folder exists but version is missing; stop"),
    }
    for entry in &rows {
        if entry.extra("metadata_encryption").is_some() {
            ensure!(key_dir(entry)?==dir,"M402: different metadata key locations");
        }
    }
    let raw = fstab::device(&rows[0])?;
    let actual = devnum(&raw)?;
    ensure!(actual==devnum("/dev/block/by-name/userdata")?,"M402: unexpected userdata device");
    let kind=probe::filesystem(Path::new(&raw))?.context("M402: missing key directory; raw userdata filesystem not recognized")?;
    let chosen=direct(&rows,&kind)?;
    ensure!(devnum(fstab::device(&chosen)?)?==actual,"M402: conflicting userdata devices");
    eprintln!("M402: verified raw {kind}, using existing matching fstab entry read-only, file encryption={}",crate::encryption::files(std::slice::from_ref(&chosen)));
    Ok(vec![chosen])
}

#[cfg(test)]
mod tests {
    use super::*;
    use skyward_block::fstab::entries;
    #[test]
    fn marble_policy() {
        let encrypted="/dev/block/by-name/userdata /data f2fs nosuid wait,metadata_encryption=aes-256-xts,keydirectory=/metadata/vold/metadata_encryption,fileencryption=ice";
        let direct_row="/dev/block/by-name/userdata /data f2fs nosuid wait,fileencryption=ice";
        let plain="/dev/block/by-name/userdata /data f2fs nosuid wait";
        let rows=entries(&format!("{encrypted}\n{direct_row}"));
        assert_eq!(direct(&rows,"f2fs").unwrap(),rows[1]);
        assert!(direct(&rows,"ext4").is_err());
        assert!(direct(&rows,"unknown").is_err());
        assert!(direct(&entries(encrypted),"f2fs").is_err());
        assert!(direct(&entries(&format!("{encrypted}\n{plain}")),"f2fs").is_err());
        assert!(direct(&entries(&format!("{direct_row}\n{plain}")),"f2fs").is_err());
        assert!(direct(&entries(plain),"f2fs").is_ok());
        assert!(direct(&entries(&plain.replace("f2fs","ext4")),"ext4").is_ok());
    }
}
