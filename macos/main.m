#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface Monitor : NSObject <NSApplicationDelegate, WKNavigationDelegate>
@property NSWindow *window;
@property WKWebView *web;
@property NSTask *task;
@property NSPipe *life;
@property NSURL *base;
@property BOOL closing;
@end

@implementation Monitor
- (void)fail:(NSString *)message {
    if (self.closing) return;
    self.closing = YES;
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--smoke-test"]) {
        fprintf(stderr, "FAILED: %s\n",message.UTF8String);
        [NSApp terminate:nil];
        return;
    }
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"AI Agent Monitor";
    alert.informativeText = message;
    [alert runModal];
    [NSApp terminate:nil];
}
- (void)menu {
    NSMenu *bar = [NSMenu new];
    NSApp.mainMenu = bar;
    NSMenu *app = [NSMenu new];
    [bar addItemWithTitle:@"" action:nil keyEquivalent:@""].submenu = app;
    [app addItemWithTitle:@"AI Agent Monitor 정보" action:@selector(orderFrontStandardAboutPanel:) keyEquivalent:@""];
    [app addItemWithTitle:@"가리기" action:@selector(hide:) keyEquivalent:@"h"];
    [app addItemWithTitle:@"AI Agent Monitor 종료" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit = [[NSMenu alloc] initWithTitle:@"편집"];
    [bar addItemWithTitle:@"편집" action:nil keyEquivalent:@""].submenu = edit;
    [edit addItemWithTitle:@"실행 취소" action:@selector(undo:) keyEquivalent:@"z"];
    [edit addItemWithTitle:@"오려두기" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"복사" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"붙여넣기" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"전체 선택" action:@selector(selectAll:) keyEquivalent:@"a"];
    NSMenu *view = [[NSMenu alloc] initWithTitle:@"보기"];
    [bar addItemWithTitle:@"보기" action:nil keyEquivalent:@""].submenu = view;
    [view addItemWithTitle:@"새로고침" action:@selector(refresh:) keyEquivalent:@"r"].target = self;
    [view addItemWithTitle:@"최소화" action:@selector(performMiniaturize:) keyEquivalent:@"m"];
    [view addItemWithTitle:@"창 닫기" action:@selector(performClose:) keyEquivalent:@"w"];
}
- (void)refresh:(id)sender { [self.web reload]; }
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    [self menu];
    NSRect screen = NSScreen.mainScreen.visibleFrame;
    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,MIN(1536,screen.size.width-32),MIN(980,screen.size.height-56))
        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskResizable|NSWindowStyleMaskClosable|NSWindowStyleMaskMiniaturizable
        backing:NSBackingStoreBuffered defer:NO];
    self.window.releasedWhenClosed = NO;
    self.window.title = @"AI Agent Monitor";
    self.window.minSize = NSMakeSize(820,550);
    self.window.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    self.window.backgroundColor = [NSColor colorWithSRGBRed:.04 green:.07 blue:.13 alpha:1];
    [self.window setFrameAutosaveName:@"MonitorWindow"];
    if (![self.window setFrameUsingName:@"MonitorWindow"]) [self.window center];
    NSProgressIndicator *spin = [[NSProgressIndicator alloc] initWithFrame:NSMakeRect(0,0,36,36)];
    spin.style = NSProgressIndicatorStyleSpinning;
    spin.translatesAutoresizingMaskIntoConstraints = NO;
    [self.window.contentView addSubview:spin];
    [spin.centerXAnchor constraintEqualToAnchor:self.window.contentView.centerXAnchor].active = YES;
    [spin.centerYAnchor constraintEqualToAnchor:self.window.contentView.centerYAnchor].active = YES;
    [spin startAnimation:nil];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activate];
    self.task = [NSTask new];
    self.task.executableURL = [NSBundle.mainBundle URLForAuxiliaryExecutable:@"MonitorServer"];
    self.life = [NSPipe pipe];
    NSPipe *ready = [NSPipe pipe];
    self.task.standardInput = self.life;
    self.task.standardOutput = ready;
    self.task.standardError = NSFileHandle.fileHandleWithNullDevice;
    __weak Monitor *owner = self;
    self.task.terminationHandler = ^(NSTask *task){
        dispatch_async(dispatch_get_main_queue(), ^{ [owner fail:@"내장 서버가 종료됐습니다. 앱을 응용 프로그램 폴더에 복사한 뒤 다시 실행하세요."]; });
    };
    NSError *error = nil;
    if (![self.task launchAndReturnError:&error]) { [self fail:error.localizedDescription]; return; }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        NSData *data = ready.fileHandleForReading.availableData;
        NSString *line = [[NSString alloc] initWithData:data encoding:NSASCIIStringEncoding];
        dispatch_async(dispatch_get_main_queue(), ^{ [self connect:line]; });
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,60*NSEC_PER_SEC),dispatch_get_main_queue(),^{
        if (!self.web) [self fail:@"세션 기록을 여는 시간이 초과됐습니다. 앱을 다시 실행하세요."];
    });
}
- (void)connect:(NSString *)line {
    if (self.closing) return;
    NSArray *parts = [[line stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] componentsSeparatedByString:@" "];
    if (parts.count!=2 || [parts[0] integerValue]<=0 || [parts[1] length]!=64) { [self fail:@"내장 서버를 시작하지 못했습니다."]; return; }
    self.base = [NSURL URLWithString:[NSString stringWithFormat:@"http://127.0.0.1:%ld/", (long)[parts[0] integerValue]]];
    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    NSString *js = [NSString stringWithFormat:
       @"(()=>{const f=window.fetch.bind(window);window.fetch=(input,init={})=>{"
        "const url=new URL(input,location.href);if(url.origin!==location.origin) return Promise.reject();"
        "const headers=new Headers(init.headers);headers.set('X-Monitor-Window','%@');"
        "return f(input,{...init,headers,redirect:'error'})}})()",parts[1]];
    [config.userContentController addUserScript:[[WKUserScript alloc] initWithSource:js injectionTime:WKUserScriptInjectionTimeAtDocumentStart forMainFrameOnly:YES]];
    self.web = [[WKWebView alloc] initWithFrame:self.window.contentView.bounds configuration:config];
    self.web.navigationDelegate = self;
    self.window.contentView = self.web;
    [self.window makeFirstResponder:self.web];
    [self.web loadRequest:[NSURLRequest requestWithURL:self.base]];
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--smoke-test"]) {
        [self performSelector:@selector(checkReady:) withObject:@20 afterDelay:1];
    }
}
- (void)checkReady:(NSNumber *)remaining {
    NSString *check = @"document.querySelector('#live')?.textContent.includes('LIVE') && document.querySelector('#providers button') && document.querySelector('#scope')?.value==='period:5m' && typeof openChat==='function' && typeof window.markdownit==='function' ? data.length : -1";
    [self.web evaluateJavaScript:check completionHandler:^(id value, NSError *error) {
        if (!error && [value isKindOfClass:NSNumber.class] && [value integerValue]>=0) {
            printf("LIVE: %ld sessions; chat and filters ready\n",(long)[value integerValue]);
            fflush(stdout);
            [NSApp terminate:nil];
        } else if (remaining.integerValue>0) {
            [self performSelector:@selector(checkReady:) withObject:@(remaining.integerValue-1) afterDelay:1];
        } else [self fail:@"WebKit dashboard readiness check failed"];
    }];
}
- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action decisionHandler:(void (^)(WKNavigationActionPolicy))handler {
    NSURL *url = action.request.URL;
    BOOL ok = [url.scheme isEqual:self.base.scheme] && [url.host isEqual:self.base.host] && [url.port isEqual:self.base.port] && [url.path isEqual:@"/"];
    handler(ok ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web { [web reload]; }
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)error {
    if (error.code!=NSURLErrorCancelled) [self fail:error.localizedDescription];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app { return YES; }
- (void)applicationWillTerminate:(NSNotification *)notification {
    self.closing = YES;
    [self.life.fileHandleForWriting closeFile];
    if (self.task.running) [self.task terminate];
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        Monitor *delegate = [Monitor new];
        app.delegate = delegate;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
    return 0;
}
