static CGFloat palette[256][3];

static void setPalette(void) {
    int ramp[] = {0,95,135,175,215,255};
    for (int n=16;n<256;n++) {
        for (int c=0;c<3;c++) {
            int level = (n-16)/(c==0 ? 36 : c==1 ? 6 : 1)%6;
            palette[n][c] = (n<232 ? ramp[level] : 8+10*(n-232))/255.;
        }
    }
    const int colors[][2]={
        {233,0x080a14},{235,0x111624},{237,0x1e2439},{238,0x353d55},
        {60,0x292349},{23,0x103537},{52,0x401e32},{22,0x103931},
        {231,0xf5f6ff},{146,0xadb6d1},{189,0xd7dbef},{121,0x7ceac3},
        {211,0xff96ac},{216,0xffc48e},{117,0x8fd8ff},{183,0xc4aeff},
        {54,0x49357e},{61,0x5c5293},{62,0x484077},{63,0x7067cd},
        {99,0x7452df},{141,0x9981ff},{177,0xb39aff},{219,0xd8beff},{225,0xf1e7ff},
        {89,0x743858},{132,0x99516c},{168,0xdc7183},{209,0xff947b},
        {215,0xffae78},{222,0xffce94},{228,0xffdeb0},{229,0xffebce},
        {18,0x12355e},{25,0x13547b},{31,0x137491},{37,0x159991},
        {44,0x28bfb1},{45,0x44dcc9},{87,0x66efe0},{123,0x88fae1},
        {159,0xb9fff5},{195,0xe4fffb},{30,0x195358}
    };
    for(size_t i=0;i<sizeof(colors)/sizeof(colors[0]);i++)
        for(int k=0;k<3;k++) palette[colors[i][0]][k]=((colors[i][1]>>(16-8*k))&255)/255.;
}
