#import <Foundation/Foundation.h>
#import <UserNotifications/UserNotifications.h>
#import <Intents/Intents.h>
#import <AppKit/AppKit.h>

int32_t atrium_macos_bundle_version(uint8_t *out, size_t capacity) {
    @autoreleasepool {
        NSBundle *bundle = NSBundle.mainBundle;
        if (![bundle.bundleIdentifier isEqualToString:@"dev.atrium.matrix"]) return 0;
        NSString *version = bundle.infoDictionary[@"CFBundleShortVersionString"];
        if (![version isKindOfClass:NSString.class] || version.length > capacity) return 0;
        NSData *bytes = [version dataUsingEncoding:NSASCIIStringEncoding];
        if (!bytes.length || bytes.length > capacity) return 0;
        [bytes getBytes:out length:bytes.length];
        return (int32_t)bytes.length;
    }
}

static NSString *atrium_nsstring_from_bytes(const uint8_t *ptr, size_t len) {
    if (ptr == NULL || len == 0) {
        return @"";
    }
    NSString *s = [[NSString alloc] initWithBytes:ptr length:len encoding:NSUTF8StringEncoding];
    return s != nil ? s : @"";
}

// Decodes any AppKit-supported image (PNG, JPEG, WebP, GIF, HEIC, TIFF) into a crisp
// square PNG (128x128px) suitable for INImage / UNNotificationAttachment.
static NSData *atrium_render_avatar_png(NSString *path) {
    if (path.length == 0) {
        return nil;
    }
    NSImage *src = [[NSImage alloc] initWithContentsOfFile:path];
    if (src == nil) {
        return nil;
    }
    NSSize srcSize = src.size;
    if (srcSize.width <= 0.0 || srcSize.height <= 0.0) {
        return nil;
    }
    const NSInteger dim = 128;
    NSBitmapImageRep *rep = [[NSBitmapImageRep alloc]
        initWithBitmapDataPlanes:NULL
                      pixelsWide:dim
                      pixelsHigh:dim
                   bitsPerSample:8
                 samplesPerPixel:4
                        hasAlpha:YES
                        isPlanar:NO
                  colorSpaceName:NSCalibratedRGBColorSpace
                     bytesPerRow:0
                    bitsPerPixel:0];
    if (rep == nil) {
        return nil;
    }
    rep.size = NSMakeSize((CGFloat)dim, (CGFloat)dim);

    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext *ctx = [NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
    [NSGraphicsContext setCurrentContext:ctx];
    ctx.imageInterpolation = NSImageInterpolationHigh;

    // Aspect-fill center crop so non-square avatars never distort.
    CGFloat scale = MAX((CGFloat)dim / srcSize.width, (CGFloat)dim / srcSize.height);
    CGFloat drawW = srcSize.width * scale;
    CGFloat drawH = srcSize.height * scale;
    NSRect dstRect = NSMakeRect(((CGFloat)dim - drawW) * 0.5, ((CGFloat)dim - drawH) * 0.5, drawW, drawH);
    [src drawInRect:dstRect fromRect:NSZeroRect operation:NSCompositingOperationCopy fraction:1.0];
    [NSGraphicsContext restoreGraphicsState];

    return [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
}

// Dispatches a native macOS notification with the sender's profile picture using
// Communication Notifications (INSendMessageIntent) when running inside Atrium.app.
// Falls back to UNNotificationAttachment if the intent update fails.
// Returns 1 if dispatched via UNUserNotificationCenter, 0 if not running in an app bundle.
int32_t atrium_macos_notify_with_avatar(
    const uint8_t *title_ptr, size_t title_len,
    const uint8_t *subtitle_ptr, size_t subtitle_len,
    const uint8_t *body_ptr, size_t body_len,
    const uint8_t *ident_ptr, size_t ident_len,
    const uint8_t *sender_id_ptr, size_t sender_id_len,
    const uint8_t *sender_name_ptr, size_t sender_name_len,
    const uint8_t *avatar_path_ptr, size_t avatar_path_len,
    int32_t play_sound
) {
    @autoreleasepool {
        NSString *bundleId = [[NSBundle mainBundle] bundleIdentifier];
        if (bundleId == nil || bundleId.length == 0) {
            return 0;
        }

        NSString *title = atrium_nsstring_from_bytes(title_ptr, title_len);
        NSString *subtitle = atrium_nsstring_from_bytes(subtitle_ptr, subtitle_len);
        NSString *body = atrium_nsstring_from_bytes(body_ptr, body_len);
        NSString *ident = atrium_nsstring_from_bytes(ident_ptr, ident_len);
        NSString *senderId = atrium_nsstring_from_bytes(sender_id_ptr, sender_id_len);
        NSString *senderName = atrium_nsstring_from_bytes(sender_name_ptr, sender_name_len);
        NSString *avatarPath = atrium_nsstring_from_bytes(avatar_path_ptr, avatar_path_len);

        if (title.length == 0) {
            title = @"Atrium";
        }
        if (senderName.length == 0) {
            senderName = subtitle.length > 0 ? subtitle : title;
        }
        if (senderId.length == 0) {
            senderId = senderName;
        }

        UNUserNotificationCenter *center = [UNUserNotificationCenter currentNotificationCenter];
        static dispatch_once_t authOnce;
        dispatch_once(&authOnce, ^{
            [center requestAuthorizationWithOptions:(UNAuthorizationOptionAlert | UNAuthorizationOptionSound | UNAuthorizationOptionBadge)
                                  completionHandler:^(BOOL granted, NSError * _Nullable error) {
                (void)granted;
                (void)error;
            }];
        });

        UNMutableNotificationContent *mutableContent = [[UNMutableNotificationContent alloc] init];
        mutableContent.title = title;
        if (subtitle.length > 0 && ![subtitle isEqualToString:title]) {
            mutableContent.subtitle = subtitle;
        }
        mutableContent.body = body;
        mutableContent.sound = play_sound ? [UNNotificationSound defaultSound] : nil;
        if (ident.length > 0) {
            mutableContent.threadIdentifier = ident;
        }

        NSData *avatarPng = atrium_render_avatar_png(avatarPath);
        UNNotificationContent *finalContent = mutableContent;

        if (avatarPng != nil && avatarPng.length > 0) {
            BOOL usedIntent = NO;
            if (@available(macOS 12.0, *)) {
                INImage *inImg = [INImage imageWithImageData:avatarPng];
                INPersonHandle *handle = [[INPersonHandle alloc]
                    initWithValue:senderId
                             type:INPersonHandleTypeUnknown];
                INPerson *person = [[INPerson alloc]
                    initWithPersonHandle:handle
                          nameComponents:nil
                             displayName:senderName
                                   image:inImg
                       contactIdentifier:nil
                        customIdentifier:senderId];

                BOOL isGroup = subtitle.length > 0 && ![subtitle isEqualToString:title];
                INSpeakableString *groupName = isGroup
                    ? [[INSpeakableString alloc] initWithSpokenPhrase:title]
                    : nil;
                NSString *convId = ident.length > 0 ? ident : senderId;

                INSendMessageIntent *intent = [[INSendMessageIntent alloc]
                            initWithRecipients:nil
                           outgoingMessageType:INOutgoingMessageTypeOutgoingMessageText
                                       content:body
                            speakableGroupName:groupName
                        conversationIdentifier:convId
                                   serviceName:@"Atrium"
                                        sender:person
                                   attachments:nil];

                NSError *intentErr = nil;
                UNNotificationContent *updated = [mutableContent contentByUpdatingWithProvider:intent error:&intentErr];
                if (updated != nil && intentErr == nil) {
                    finalContent = updated;
                    usedIntent = YES;
                }
            }

            if (!usedIntent) {
                NSString *tmpName = [NSString stringWithFormat:@"atrium-notif-%@.png", [[NSUUID UUID] UUIDString]];
                NSURL *tmpUrl = [NSURL fileURLWithPath:[NSTemporaryDirectory() stringByAppendingPathComponent:tmpName]];
                if ([avatarPng writeToURL:tmpUrl atomically:YES]) {
                    NSError *attErr = nil;
                    UNNotificationAttachment *att = [UNNotificationAttachment
                        attachmentWithIdentifier:@"avatar"
                                             URL:tmpUrl
                                         options:@{ UNNotificationAttachmentOptionsTypeHintKey: @"public.png" }
                                           error:&attErr];
                    if (att != nil && attErr == nil) {
                        mutableContent.attachments = @[att];
                    }
                }
            }
        }

        NSString *reqId = ident.length > 0
            ? [NSString stringWithFormat:@"%@-%@", ident, [[NSUUID UUID] UUIDString]]
            : [[NSUUID UUID] UUIDString];
        UNNotificationRequest *req = [UNNotificationRequest requestWithIdentifier:reqId content:finalContent trigger:nil];
        [center addNotificationRequest:req withCompletionHandler:^(NSError * _Nullable error) {
            (void)error;
        }];
        return 1;
    }
}

// Preserve the original authority and encoding. Reading NSURL.path would
// discard the host and resolving file references could touch the file.
int32_t atrium_macos_file_offer(uint8_t *out, size_t capacity) {
    if (![NSThread isMainThread]) return 0;
    @autoreleasepool {
        @try {
            NSPasteboard *board = NSPasteboard.generalPasteboard;
            NSInteger change = board.changeCount;
            NSArray<NSPasteboardItem *> *items = board.pasteboardItems;
            if (items.count != 1) return 0;
            NSPasteboardItem *item = items.firstObject;
            if (![item.types containsObject:NSPasteboardTypeFileURL]) return 0;
            NSString *url = [item stringForType:NSPasteboardTypeFileURL];
            if (!url || [url rangeOfCharacterFromSet:NSCharacterSet.newlineCharacterSet].location != NSNotFound) return 0;
            NSData *data = [url dataUsingEncoding:NSUTF8StringEncoding];
            if (!data.length || data.length > capacity || data.length > INT32_MAX || change != board.changeCount) return 0;
            [data getBytes:out length:data.length];
            return (int32_t)data.length;
        } @catch (__unused NSException *exception) {
            return 0;
        }
    }
}
