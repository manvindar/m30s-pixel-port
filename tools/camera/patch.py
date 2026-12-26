"""Patch the Beta 6 error callbacks. Do not retry storage or policy failures."""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
handler = root / "smali/com/android/camera/FatalErrorHandlerImpl.smali"
src = handler.read_text()
for method in ["onCameraOpenFailure", "onCameraReconnectFailure", "onGenericCameraAccessFailure", "handleFatalError"]:
    marker = ".method public " + method + "("
    if src.count(marker) != 1:
        raise ValueError(marker)
    start = src.index("\n", src.index(".locals", src.index(marker)))
    guard = ""
    if method == "handleFatalError":
        guard = """
    sget-object v0, Lcom/android/camera/FatalErrorHandler$Reason;->CANNOT_CONNECT_TO_CAMERA:Lcom/android/camera/FatalErrorHandler$Reason;
    if-eq p1, v0, :retry_camera
    sget-object v0, Lcom/android/camera/FatalErrorHandler$Reason;->CAMERA_HAL_FAILED:Lcom/android/camera/FatalErrorHandler$Reason;
    if-ne p1, v0, :original_error
    :retry_camera
"""
    src = src[:start] + guard + """
    iget-object v0, p0, Lcom/android/camera/FatalErrorHandlerImpl;->mActivity:Landroid/app/Activity;
    invoke-static {v0}, Lcom/android/camera/CameraRetry;->schedule(Landroid/app/Activity;)Z
    move-result v0
    if-eqz v0, :original_error
    return-void
    :original_error
""" + src[start:]
handler.write_text(src)
activity = handler.with_name("CameraActivity.smali")
src = activity.read_text()
marker = ".method public onResumeTasks()V\n    .locals 3\n"
if src.count(marker) != 1:
    raise ValueError("Unexpected resume method")
activity.write_text(src.replace(marker, marker + """
    invoke-static {p0}, Lcom/android/camera/HighRes;->attach(Landroid/app/Activity;)V
"""))
