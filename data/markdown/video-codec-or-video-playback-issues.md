### **Try a different video player**

To improve the supportability of different codecs, we provided users options to use different video players on different devices.

For example, with OptiSigns Pro player, you can choose to use HTML5 video player or MPV player for video playback on the OptiSigns portal under Edit Screen. Or if you are using RPi with OptiSigns pre-built image, you can choose between HTML5 Video Player, OMX player or MPV player.

![](https://support.optisigns.com/hc/article_attachments/33541399817619)

If you are using Android devices, you can open the side menu of the player and go to Video Player Settings. This will allow you to change between Texture View and Surface View. Changing from the default Texture View to Surface View may provide better performance on certain hardware if the hardware is optimized only for Surface View. ![](https://support.optisigns.com/hc/article_attachments/33541375854355)

### **Re-encode the video**

H264 is the most widely supported codec, VP9 and HEVC(H265) are well supported by a lot of the hardware as well. However, there could be times when codec is not recognized or support by your devices. For example, here's a link to Amazon's [supported codec](https://developer.amazon.com/docs/fire-tv/device-specifications.html).

To solve the problem you will need to convert/re-encode your video into something that Amazon or your Android device support.

There's a [Handbreak is a free](https://handbrake.fr/) and very popular software to do that. It runs on Windows, Mac and Linux.

To re-encode your video.

Download, Run Handbreak.

Drag your video in there.

![](https://static.wixstatic.com/media/e48f7f_13b3c91823cf4467a56ca8d221b9b043~mv2.jpg/v1/fill/w_1257,h_842,al_c,q_90/e48f7f_13b3c91823cf4467a56ca8d221b9b043~mv2.webp)

Select the output format you desired.

Amazon, Android or General would work. Pick appropriate video resolution you want too.

![](https://static.wixstatic.com/media/e48f7f_82c690e3d69f4e23a49e1f209e119299~mv2.jpg/v1/fill/w_1257,h_842,al_c,q_90/e48f7f_82c690e3d69f4e23a49e1f209e119299~mv2.webp)

Select a location you want the new video file to be output to.

Click Start.

![](https://static.wixstatic.com/media/e48f7f_5ffa6467b7ee4474a3fbc6e7d9bb9918~mv2.jpg/v1/fill/w_1257,h_842,al_c,q_90/e48f7f_5ffa6467b7ee4474a3fbc6e7d9bb9918~mv2.webp)

Depend on video length and quality, and how fast your computer is. It could take some time.

When it's done, you can upload the file back to OptiSigns and assign to your playlists, screens.

If you have further questions, issues, please feel free to contact us at [support@optisigns.com](mailto:support@optisigns.com)